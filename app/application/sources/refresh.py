"""Прогін джерел: усі увімкнені компанії й стрічки всіх користувачів.

Кожну ціль (платформа + слаг компанії чи запит стрічки) адаптер читає один раз, навіть якщо на неї
підписано кількох користувачів; імпорт іде кожному за його профілем. Джерело користувача —
окрема транзакція: вакансії й стан прогону комітяться разом, збій чи крах пізнішого джерела
раніших не відкочує."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_sources import JobSource, Keep
from application.ports.sources import SourceGone, SourceRunUnitOfWork
from application.sources.imports import SourceImportUseCases
from domain.profile.profile import Profile
from domain.sources.failure import FailureReason, SourceError
from domain.sources.filtering import listing_skip_reason
from domain.sources.importing import ImportSummary
from domain.sources.kinds import SourceKind
from domain.sources.posting import Posting
from domain.sources.run import (
    RefreshReport,
    SourceRun,
    Subscription,
    SubscriptionRun,
)
from domain.sources.target import SourceTarget


class SourceRunUseCases:
    def __init__(
        self,
        unit_of_work: Callable[[], SourceRunUnitOfWork],
        sources: Mapping[SourceKind, JobSource],
        clock: Clock,
        ids: IdGenerator,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._sources = sources
        self._clock = clock
        self._imports = SourceImportUseCases(unit_of_work, clock, ids)

    async def refresh_sources(self) -> RefreshReport:
        """Читає всі увімкнені джерела й імпортує вакансії; стан кожного джерела користувача —
        один рядок (час, лічильники, код помилки). Збій джерела (`SourceError`, чи нема адаптера
        — `unsupported`) іде в його стан, решта продовжує; так само будь-який інший збій читання
        (`invalid`). Збій імпорту, стану чи коміту одного джерела так само: його транзакцію відкочено,
        у стан іде `invalid` з нульовими лічильниками; збій читання профілів цілі — те саме для всіх
        її підписок. Джерело, видалене посеред прогону, пропускається. Прогін, що вже йде в
        іншому процесі, нічого не робить (`locked`). Після прогону всі запити «оновити зараз»,
        що чекали, позначені виконаними."""
        # Лок транзакційний: тримає ця транзакція, яка нічого не пише, до кінця прогону.
        async with self._unit_of_work() as guard:
            if not await guard.source_runs.lock():
                return RefreshReport(locked=True)
            report = RefreshReport()
            for target, subscriptions in _by_target(await guard.source_runs.enabled()):
                await self._refresh_target(guard, target, subscriptions, report)
            await self._mark_requests_handled()
            return report

    async def _mark_requests_handled(self) -> None:
        """Прогін виконав усі запити «оновити зараз», що чекали, — усіх користувачів."""
        async with self._unit_of_work() as uow:
            await uow.source_refresh_requests.mark_handled(self._clock.now())
            await uow.commit()

    async def _refresh_target(
        self,
        guard: SourceRunUnitOfWork,
        target: SourceTarget,
        subscriptions: Sequence[Subscription],
        report: RefreshReport,
    ) -> None:
        try:
            profiles = await self._profiles_of(subscriptions)
        except Exception:
            # Профілі не прочитано: ціль не читається, усім її підписникам — стан збою.
            report.targets += 1
            for subscription in subscriptions:
                await self._record_failure(subscription, report)
            return
        postings, error = await self._read(target, _keep_for(profiles))
        report.targets += 1
        for subscription in subscriptions:
            try:
                run = await self._import_one(subscription, postings, error)
            except SourceGone:
                # Видалено посеред прогону: його транзакція відкочена, решта йде далі.
                continue
            except Exception:
                # Збій імпорту, збереження стану чи коміту одного джерела: його транзакцію
                # відкочено, у стан іде `invalid` з нульовими лічильниками. Текст винятку
                # не зберігається (як і в `_read`): він може містити шматок чужого вмісту.
                await self._record_failure(subscription, report)
                continue
            report.runs.append(SubscriptionRun(subscription, run))

    async def _profiles_of(
        self, subscriptions: Sequence[Subscription]
    ) -> list[Profile]:
        """Профілі підписників цілі — окремою транзакцією: збій читання не псує лок прогону."""
        async with self._unit_of_work() as uow:
            return [await uow.profiles.get(sub.user_id) for sub in subscriptions]

    async def _record_failure(
        self, subscription: Subscription, report: RefreshReport
    ) -> None:
        """Стан збою джерела окремою транзакцією: код `invalid`, лічильники 0. Джерело видалили —
        пропускається; не вдалося й це — стан лишається попереднім, прогін іде далі."""
        run = SourceRun(self._clock.now(), ImportSummary(), FailureReason.INVALID)
        # Не вдалося й це — лишається попередній стан; збій усе одно потрапляє у звіт прогону.
        with suppress(Exception):
            try:
                async with self._unit_of_work() as uow:
                    await uow.source_runs.save(subscription, run)
                    await uow.commit()
            except SourceGone:
                return
        report.runs.append(SubscriptionRun(subscription, run))

    async def _import_one(
        self,
        subscription: Subscription,
        postings: list[Posting],
        error: FailureReason | None,
    ) -> SourceRun:
        async with self._unit_of_work() as uow:
            summary = ImportSummary()
            if error is None:
                summary = await self._imports.import_in(
                    uow,
                    subscription.user_id,
                    subscription.kind,
                    postings,
                    subscription.name,
                )
            run = SourceRun(self._clock.now(), summary, error)
            await uow.source_runs.save(subscription, run)
            await uow.commit()
        return run

    async def _read(
        self, target: SourceTarget, keep: Keep
    ) -> tuple[list[Posting], FailureReason | None]:
        source = self._sources.get(target.kind)
        if source is None:
            return [], FailureReason.UNSUPPORTED
        try:
            return await source.fetch(target, keep), None
        except SourceError as exc:
            return [], exc.reason
        except Exception:
            # Збій адаптера не обриває прогін. Текст винятку може містити шматок недовіреної
            # відповіді джерела, тому він нікуди не йде: у стан і аудит — лише код `invalid`.
            return [], FailureReason.INVALID


def _keep_for(profiles: Sequence[Profile]) -> Keep:
    """Попередній фільтр цілі: вакансія зі списку потрібна, якщо проходить фільтр профілю хоч
    одного, хто на неї підписаний (ціль читається один раз для всіх)."""

    def keep(posting: Posting) -> bool:
        return any(
            listing_skip_reason(posting, profile) is None for profile in profiles
        )

    return keep


def _by_target(
    subscriptions: Sequence[Subscription],
) -> list[tuple[SourceTarget, list[Subscription]]]:
    """Підписки за ціллю, у порядку першої появи. Назва компанії — своя в кожного користувача,
    тож у спільну ціль вона не входить."""
    groups: dict[SourceTarget, list[Subscription]] = {}
    for subscription in subscriptions:
        target = SourceTarget(subscription.kind, subscription.ref)
        groups.setdefault(target, []).append(subscription)
    return list(groups.items())
