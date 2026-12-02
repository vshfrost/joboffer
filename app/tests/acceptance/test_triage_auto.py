"""Кроки для features/triage_auto.feature: тріаж за правилами (cron без LLM) на Postgres.

Користувач — за іменем у родовому відмінку чи називному: `"Богдан"` і `"Богдана"` — один і той самий
(ім'я зводиться до називного словником `NOMINATIVE`). Вакансія — за номером на користувача."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.triage.auto import (
    AutoTriageReport,
    AutoTriageUseCases,
    ComparisonReport,
)
from domain.analysis.analysis import JobAnalysis
from domain.analysis.ids import AnalysisId
from domain.applications.application import (
    ApplicationChannel,
    ApplicationStatus,
    NewApplication,
)
from domain.facts.fact import FactKind, NewFact
from domain.facts.ids import FactId
from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from domain.jobs.job import NewJob
from domain.profile.modes import Seniority, WorkMode
from domain.profile.profile import Profile
from domain.triage.ids import TriageId
from domain.triage.triage import Triage, TriageEntry, TriageSource, TriageVerdict
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.clock import FakeClock
from tests.support.database import Database
from tests.support.ids import SequentialIds
from tests.support.users import create_user

scenarios("features/triage_auto.feature")

NOMINATIVE = {
    "Богдана": "Богдан",
    "Олени": "Олена",
}


def nominative(name: str) -> str:
    return NOMINATIVE.get(name, name)


class FlakyTriage:
    """Репозиторій тріажу, що падає на збереженні для вибраних користувачів, як збій бази."""

    def __init__(self, inner: Any, failing: set[UserId]) -> None:
        self._inner = inner
        self._failing = failing

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def save_auto(self, user_id: UserId, *args: Any) -> None:
        if user_id in self._failing:
            raise RuntimeError("Збій бази")
        await self._inner.save_auto(user_id, *args)


class FlakyUnitOfWork:
    def __init__(self, inner: Any, failing: set[UserId]) -> None:
        self._inner = inner
        self._failing = failing

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    @property
    def triage(self) -> FlakyTriage:
        return FlakyTriage(self._inner.triage, self._failing)

    async def __aenter__(self) -> FlakyUnitOfWork:
        await self._inner.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self._inner.__aexit__(*exc)


class World:
    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
        db: Database,
    ) -> None:
        self.portal = portal
        self.clock = clock
        self.ids = ids
        self.uow_factory = uow_factory
        self.db = db
        self.failing: set[UserId] = set()
        self.bare_jobs = 0
        self.lock_holder: Any = None
        self.users: dict[str, UserId] = {}
        self.run_report: AutoTriageReport | None = None
        self.comparison: ComparisonReport | None = None
        self.auto = AutoTriageUseCases(
            lambda: FlakyUnitOfWork(uow_factory(), self.failing),
            clock,
            ids,
        )

    def hold_lock(self) -> None:
        """Інший прогін тримає лок: відкрита транзакція з advisory-локом, доки сценарій не закінчиться."""

        async def hold() -> Any:
            holder = self.uow_factory()
            await holder.__aenter__()
            assert await holder.triage.lock()
            return holder

        self.lock_holder = self.portal.call(hold)

    def release_lock(self) -> None:
        if self.lock_holder is not None:
            self.portal.call(self.lock_holder.__aexit__, None, None, None)

    def user(self, name: str) -> UserId:
        return self.users[nominative(name)]

    def add_user(self, name: str) -> None:
        user_id = UserId(self.ids.new())
        create_user(self.portal, self.uow_factory, user_id, name, self.clock.now())
        self.users[name] = user_id

    def add_bare_job(self, user: UserId) -> int:
        """Вакансія без вимог; текст різний, бо база не пускає двох однакових вакансій користувача."""
        self.bare_jobs += 1
        return self.add_job(user, f"Great job. Number {self.bare_jobs}.")

    def add_bare_jobs(self, user: UserId, count: int) -> None:
        """Пачка вакансій без вимог в одній транзакції, кожна на хвилину новіша за попередню."""
        stamps = []
        for _ in range(count):
            self.bare_jobs += 1
            self.clock.advance(timedelta(minutes=1))
            stamps.append((f"Great job. Number {self.bare_jobs}.", self.clock.now()))

        async def run() -> None:
            async with self.uow_factory() as uow:
                for text, now in stamps:
                    await uow.jobs.add(
                        user,
                        JobId(self.ids.new()),
                        NewJob(text=text, title="Engineer", company="Acme"),
                        now,
                    )
                await uow.commit()

        self.portal.call(run)

    def add_job(self, user: UserId, text: str | None, title: str = "Engineer") -> int:
        """Вакансія користувача; кожна на хвилину новіша за попередню."""
        self.clock.advance(timedelta(minutes=1))

        async def run() -> int:
            async with self.uow_factory() as uow:
                number = await uow.jobs.add(
                    user,
                    JobId(self.ids.new()),
                    NewJob(text=text, title=title, company="Acme"),
                    self.clock.now(),
                )
                await uow.commit()
                return number

        return self.portal.call(run)

    def add_fact(self, user: UserId, text: str, confirmed: bool) -> None:
        async def run() -> None:
            async with self.uow_factory() as uow:
                added = await uow.facts.add(
                    user,
                    FactId(self.ids.new()),
                    NewFact.parse(kind=FactKind.SKILL.value, text=text),
                    self.clock.now(),
                )
                if confirmed:
                    await uow.facts.confirm(user, [added.number], self.clock.now())
                await uow.commit()

        self.portal.call(run)

    def job_id(self, user: UserId, number: int) -> Any:
        async def run() -> Any:
            async with self.uow_factory() as uow:
                job = await uow.jobs.get(user, number)
                assert job is not None
                return job.id

        return self.portal.call(run)

    def triaged(self, user: UserId, number: int) -> Triage | None:
        async def run() -> Triage | None:
            async with self.uow_factory() as uow:
                return await uow.jobs.get_triage(user, number)

        return self.portal.call(run)


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
    db: Database,
) -> Iterator[World]:
    held = World(portal, clock, ids, uow_factory, db)
    yield held
    held.release_lock()


def requirements(items: str) -> str:
    return "Requirements:\n" + "\n".join(items.split(";"))


# --- передумови --------------------------------------------------------------------------------


@given(parsers.parse('є користувач "{name}"'))
def _user(world: World, name: str) -> None:
    world.add_user(name)


@given(parsers.parse('{name} підтвердив факти "{facts}"'))
@given(parsers.parse('{name} підтвердила факти "{facts}"'))
def _confirmed(world: World, name: str, facts: str) -> None:
    for text in facts.split(";"):
        world.add_fact(world.user(name.strip('"')), text, confirmed=True)


@given(parsers.parse('{name} має непідтверджений факт "{fact}"'))
def _unconfirmed(world: World, name: str, fact: str) -> None:
    world.add_fact(world.user(name.strip('"')), fact, confirmed=False)


@given(parsers.parse('у "{name}" є вакансія з вимогами "{items}"'))
def _job_with(world: World, name: str, items: str) -> None:
    world.add_job(world.user(name), requirements(items))


@given(parsers.parse('у "{name}" є вакансія без вимог'))
def _job_bare(world: World, name: str) -> None:
    world.add_bare_job(world.user(name))


@given(parsers.parse('у "{name}" є {count:d} вакансій без вимог'))
def _jobs_bare(world: World, name: str, count: int) -> None:
    world.add_bare_jobs(world.user(name), count)


@given(parsers.parse('агент оцінив вакансію {number:d} "{name}" скором {score:d}'))
def _agent_triage(world: World, number: int, name: str, score: int) -> None:
    user = world.user(name)
    entry = TriageEntry(number, score, TriageVerdict.ANALYSE, "Claude: add")
    job_id = world.job_id(user, number)

    async def run() -> None:
        async with world.uow_factory() as uow:
            await uow.triage.save(
                user, [(TriageId(world.ids.new()), job_id, entry)], world.clock.now()
            )
            await uow.commit()

    world.portal.call(run)


@given(parsers.parse('вакансія {number:d} "{name}" має аналіз зі скором {score:d}'))
def _analysis(world: World, number: int, name: str, score: int) -> None:
    user = world.user(name)
    job_id = world.job_id(user, number)

    async def run() -> None:
        async with world.uow_factory() as uow:
            await uow.analyses.save(
                user,
                AnalysisId(world.ids.new()),
                job_id,
                JobAnalysis(score=score, summary="S."),
                (),
                world.clock.now(),
            )
            await uow.commit()

    world.portal.call(run)


@given(parsers.parse('у "{name}" є вакансія без тексту'))
def _job_without_text(world: World, name: str) -> None:
    world.add_job(world.user(name), None, "Alert")


@given(parsers.parse('вакансію {number:d} "{name}" приховано'))
def _hidden(world: World, number: int, name: str) -> None:
    user = world.user(name)

    async def run() -> None:
        async with world.uow_factory() as uow:
            await uow.jobs.dismiss(user, [number], "не цікаво", world.clock.now())
            await uow.commit()

    world.portal.call(run)


@given(
    parsers.parse('вакансію {number:d} "{name}" закрито подачею у статусі "{status}"')
)
def _application(world: World, number: int, name: str, status: str) -> None:
    user = world.user(name)
    details = NewApplication(
        applied_on=date(2026, 1, 1), channel=ApplicationChannel.EMAIL
    )

    async def run() -> None:
        async with world.uow_factory() as uow:
            now = world.clock.now()
            await uow.applications.save(user, number, details, now)
            await uow.applications.set_status(
                user, number, ApplicationStatus(status), now
            )
            await uow.commit()

    world.portal.call(run)


@given("інший прогін тримає лок")
def _locked(world: World) -> None:
    world.hold_lock()


@given(parsers.parse('збій бази для "{name}"'))
def _failing(world: World, name: str) -> None:
    world.failing = {world.user(name)}


# --- дії ---------------------------------------------------------------------------------------


@given("запускається тріаж за правилами")
@when("запускається тріаж за правилами")
def _run(world: World) -> None:
    world.run_report = world.portal.call(world.auto.run)


@when("формується звіт порівняння")
def _report(world: World) -> None:
    world.comparison = world.portal.call(world.auto.report)


# --- результат ---------------------------------------------------------------------------------


def run_report(world: World) -> AutoTriageReport:
    assert world.run_report is not None, "прогін не запускали"
    return world.run_report


@then(
    parsers.parse("прогін обробив {users:d} користувачів і оцінив {triaged:d} вакансій")
)
def _counts(world: World, users: int, triaged: int) -> None:
    report = run_report(world)
    assert (report.users, report.triaged) == (users, triaged)


@then(parsers.parse("прогін оцінив {triaged:d} вакансій"))
def _triaged(world: World, triaged: int) -> None:
    assert run_report(world).triaged == triaged


@then("прогін заблоковано")
def _is_locked(world: World) -> None:
    assert run_report(world).locked is True


@then(parsers.parse('у прогоні збій "{name}" з кодом "{code}"'))
def _failure(world: World, name: str, code: str) -> None:
    assert run_report(world).failures == [(world.user(name), code)]


@then(
    parsers.parse(
        'вакансія {number:d} "{name}" має тріаж правил: скор {score:d}, вердикт "{verdict}"'
    )
)
def _rules_triage(
    world: World, number: int, name: str, score: int, verdict: str
) -> None:
    triage = world.triaged(world.user(name), number)
    assert triage is not None, "тріажу нема"
    assert (triage.score, triage.verdict.value, triage.source) == (
        score,
        verdict,
        TriageSource.RULES,
    )


@then(
    parsers.parse('вакансія {number:d} "{name}" має тріаж агента зі скором {score:d}')
)
def _agent_kept(world: World, number: int, name: str, score: int) -> None:
    triage = world.triaged(world.user(name), number)
    assert triage is not None
    assert (triage.score, triage.source) == (score, TriageSource.AGENT)


@then(parsers.parse('вакансія {number:d} "{name}" без тріажу'))
def _no_triage(world: World, number: int, name: str) -> None:
    assert world.triaged(world.user(name), number) is None


@then(parsers.parse('у "{name}" оцінено {count:d} вакансій'))
def _count(world: World, name: str, count: int) -> None:
    user = world.user(name)
    assert (
        world.db.scalar(
            "SELECT count(*) FROM job_triage WHERE user_id = :user", user=user.value
        )
        == count
    )


def comparison(world: World) -> ComparisonReport:
    assert world.comparison is not None, "звіт не формували"
    return world.comparison


@then(
    parsers.parse(
        "у звіті порівняно {compared:d} вакансій, однаковий вердикт у {agreed:d}, "
        "середня різниця {gap:f}"
    )
)
def _compared(world: World, compared: int, agreed: int, gap: float) -> None:
    report = comparison(world)
    assert (report.compared, report.agreed) == (compared, agreed)
    assert report.mean_gap == pytest.approx(gap)


@then(parsers.parse("у звіті в черзі {pending:d} вакансій"))
def _pending(world: World, pending: int) -> None:
    assert comparison(world).pending == pending


# --- профіль і вакансії з назвою -----------------------------------------------------------------


def split(value: str) -> tuple[str, ...]:
    return tuple(value.split(";"))


def _target(profile: Profile, **changes: Any) -> Profile:
    return replace(profile, target=replace(profile.target, **changes))


def _rules(profile: Profile, **changes: Any) -> Profile:
    return replace(profile, rules=replace(profile.rules, **changes))


def _locations(profile: Profile, **changes: Any) -> Profile:
    return replace(profile, locations=replace(profile.locations, **changes))


# Назва поля форми профілю → як змінити профіль за текстом значення.
FIELDS: dict[str, Callable[[Profile, str], Profile]] = {
    "ролі": lambda p, v: _target(p, roles=split(v)),
    "рівні": lambda p, v: _target(p, seniority=frozenset(map(Seniority, split(v)))),
    "домени": lambda p, v: _target(p, target_domains=split(v)),
    "мінімальна зарплата": lambda p, v: _target(p, min_salary_eur=int(v)),
    "стоп-слова": lambda p, v: _rules(p, stop_words=split(v)),
    "виключення в назві": lambda p, v: _rules(p, title_exclude=split(v)),
    "формати": lambda p, v: _locations(
        p, work_modes=frozenset(map(WorkMode, split(v)))
    ),
    "невідомий формат": lambda p, v: _locations(p, include_unknown_mode=v == "так"),
}


@given(parsers.parse('у профілі "{name}" {field} "{value}"'))
def _profile_field(world: World, name: str, field: str, value: str) -> None:
    user = world.user(name)

    async def run() -> None:
        async with world.uow_factory() as uow:
            current = await uow.profiles.get(user)
            await uow.profiles.replace(
                user, FIELDS[field](current, value), world.clock.now()
            )
            await uow.commit()

    world.portal.call(run)


@given(parsers.parse('у "{name}" є вакансія "{title}" з текстом "{text}"'))
def _job_titled(world: World, name: str, title: str, text: str) -> None:
    world.add_job(world.user(name), text, title)


@then(parsers.parse('вакансія {number:d} "{name}" має скор {score:d}'))
def _score(world: World, number: int, name: str, score: int) -> None:
    triage = world.triaged(world.user(name), number)
    assert triage is not None, "тріажу нема"
    assert triage.score == score


@then(
    parsers.parse(
        'вакансія {number:d} "{name}" має тріаж правил: причина "{reason}", вердикт "{verdict}"'
    )
)
def _reason(world: World, number: int, name: str, reason: str, verdict: str) -> None:
    triage = world.triaged(world.user(name), number)
    assert triage is not None, "тріажу нема"
    assert (triage.reason, triage.verdict.value) == (reason, verdict)
