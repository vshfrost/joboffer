"""Кроки для features/triage_auto.feature: тріаж за правилами (cron без LLM) через in-memory адаптери.

Користувач — за іменем у родовому відмінку чи називному: `"Богдан"` і `"Богдана"` — один і той самий
(ім'я зводиться до називного словником `NOMINATIVE`). Вакансія — за номером на користувача."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.triage.auto import (
    AutoTriageReport,
    AutoTriageUseCases,
    ComparisonReport,
)
from domain.analysis.analysis import Analysis, JobAnalysis
from domain.facts.fact import Fact, FactKind
from domain.facts.ids import FactId
from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from domain.jobs.job import NewJob
from domain.profile.modes import Seniority, WorkMode
from domain.profile.profile import Profile
from domain.triage.triage import Triage, TriageSource, TriageVerdict
from tests.support.clock import FakeClock
from tests.support.facts import Store as FactStore
from tests.support.ids import SequentialIds
from tests.support.jobs import InMemoryJobUnitOfWork, Store
from tests.support.triage import AutoRun, InMemoryAutoTriageUnitOfWork

scenarios("features/triage_auto.feature")

NOMINATIVE = {
    "Богдана": "Богдан",
    "Олени": "Олена",
}


def nominative(name: str) -> str:
    return NOMINATIVE.get(name, name)


class World:
    def __init__(
        self, portal: BlockingPortal, clock: FakeClock, ids: SequentialIds
    ) -> None:
        self.portal = portal
        self.clock = clock
        self.ids = ids
        self.store = Store.empty()
        self.profiles: dict[UserId, Profile] = {}
        self.facts = FactStore.empty()
        self.run_state = AutoRun()
        self.users: dict[str, UserId] = {}
        self.run_report: AutoTriageReport | None = None
        self.comparison: ComparisonReport | None = None
        self.auto = AutoTriageUseCases(
            lambda: InMemoryAutoTriageUnitOfWork(
                self.store, self.profiles, self.facts, self.run_state
            ),
            clock,
            ids,
        )

    def user(self, name: str) -> UserId:
        return self.users[nominative(name)]

    def add_user(self, name: str) -> None:
        self.users[name] = UserId(self.ids.new())

    def add_job(self, user: UserId, text: str | None, title: str = "Engineer") -> int:
        """Вакансія користувача; кожна на хвилину новіша за попередню."""
        self.clock.advance(timedelta(minutes=1))

        async def run() -> int:
            async with InMemoryJobUnitOfWork(self.store) as uow:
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
        number = 1 + sum(1 for owner, _ in self.facts.facts if owner == user)
        self.facts.facts[(user, number)] = Fact(
            FactId(self.ids.new()),
            number,
            FactKind.SKILL,
            text,
            confirmed,
            self.clock.now(),
            self.clock.now(),
        )

    def triaged(self, user: UserId, number: int) -> Triage | None:
        return self.store.triage.get((user, number))


@pytest.fixture
def world(portal: BlockingPortal, clock: FakeClock, ids: SequentialIds) -> World:
    return World(portal, clock, ids)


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
    world.add_job(world.user(name), "Great job.")


@given(parsers.parse('у "{name}" є {count:d} вакансій без вимог'))
def _jobs_bare(world: World, name: str, count: int) -> None:
    for _ in range(count):
        world.add_job(world.user(name), "Great job.")


@given(parsers.parse('агент оцінив вакансію {number:d} "{name}" скором {score:d}'))
def _agent_triage(world: World, number: int, name: str, score: int) -> None:
    world.store.triage[(world.user(name), number)] = Triage(
        number, score, TriageVerdict.ANALYSE, "Claude: add", world.clock.now()
    )


@given(parsers.parse('вакансія {number:d} "{name}" має аналіз зі скором {score:d}'))
def _analysis(world: World, number: int, name: str, score: int) -> None:
    world.store.analyses[(world.user(name), number)] = Analysis(
        number, JobAnalysis(score=score, summary="S."), (), world.clock.now()
    )


@given("інший прогін тримає лок")
def _locked(world: World) -> None:
    world.run_state.locked = True


@given(parsers.parse('збій бази для "{name}"'))
def _failing(world: World, name: str) -> None:
    world.run_state.failing = {world.user(name)}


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
    assert sum(1 for owner, _ in world.store.triage if owner == user) == count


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
    world.profiles[user] = FIELDS[field](world.profiles.get(user, Profile()), value)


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
