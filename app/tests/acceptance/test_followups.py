"""Кроки для features/followups_*.feature: use cases follow-up + подачі в Postgres.

Користувачі — «Богдан» і «Наталя». Час задається за Мадридом і лише вперед. Нагадування в кроках
називаються номером вакансії; його `action_id` береться з останнього списку для чату поточного користувача.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given as bdd_given
from pytest_bdd import parsers, scenarios
from pytest_bdd import then as bdd_then
from pytest_bdd import when as bdd_when

from application.contracts.actor import Actor
from application.contracts.followups import DueItemData, DueUserData
from domain.shared.errors import DomainError, InvalidFields
from domain.shared.local_time import MADRID, local_minute
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.applications import ApplicationWorld
from tests.support.clock import FakeClock
from tests.support.followups import WEB, FollowupWorld
from tests.support.ids import SequentialIds

scenarios(
    "features/followups_due.feature",
    "features/followups_actions.feature",
    "features/followups_users.feature",
)


def rx(pattern: str) -> Any:
    return parsers.re(pattern)


class World:
    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
    ) -> None:
        self.core = ApplicationWorld(portal, clock, ids, uow_factory)
        self.followups = FollowupWorld(self.core)
        self.actors = {"Богдан": self.core.alice, "Наталя": self.core.bob}
        self.actor: Actor = self.core.alice
        self.chats: dict[str, int] = {}
        self.listing: tuple[DueUserData, ...] = ()
        self.action_ids: dict[tuple[int, int], str] = {}
        self.error: DomainError | None = None
        self.succeeded = False

    @property
    def chat(self) -> int:
        name = next(n for n, a in self.actors.items() if a is self.actor)
        return self.chats[name]

    def action_id(self, job: int) -> str:
        found = self.action_ids.get((self.chat, job))
        assert found is not None, f"у списку для чату {self.chat} нема вакансії {job}"
        return found

    def attempt(self, call: Callable[[], Any]) -> None:
        self.error = None
        self.succeeded = False
        try:
            call()
        except DomainError as error:
            self.error = error
        else:
            self.succeeded = True

    def items(self, chat: int) -> dict[int, DueItemData]:
        found = [group for group in self.listing if group.chat_id == chat]
        return {item.job_number: item for group in found for item in group.items}


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
) -> World:
    return World(portal, clock, ids, uow_factory)


def numbers(text: str) -> list[int]:
    return [int(part) for part in text.split(";") if part.strip()]


# --- передумови -----------------------------------------------------------------------------


@bdd_given(rx(r'^я — користувач "(?P<name>[^"]*)"$'))
@bdd_given(rx(r'^я стаю користувачем "(?P<name>[^"]*)"$'))
@bdd_when(rx(r'^я стаю користувачем "(?P<name>[^"]*)"$'))
def become_user(world: World, name: str) -> None:
    world.actor = world.actors[name]


@bdd_given(rx(r'^за Мадридом зараз "(?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d)"$'))
@bdd_when(rx(r'^за Мадридом зараз "(?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d)"$'))
def clock_is(world: World, moment: str) -> None:
    target = datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(tzinfo=MADRID)
    world.core.clock.advance(target - world.core.clock.now())


@bdd_given(rx(r"^минає (?:(?P<days>\d+) діб )?(?P<hours>\d+) год$"))
@bdd_when(rx(r"^минає (?:(?P<days>\d+) діб )?(?P<hours>\d+) год$"))
def time_passes(world: World, hours: str, days: str | None = None) -> None:
    world.core.clock.advance(timedelta(days=int(days or 0), hours=int(hours)))


@bdd_given(
    rx(r'^в користувача "(?P<name>[^"]*)" підключено Telegram з chat_id (?P<chat>\d+)$')
)
def telegram_connected(world: World, name: str, chat: str) -> None:
    world.chats[name] = int(chat)
    world.followups.connect_telegram(world.actors[name], int(chat))


@bdd_given(rx(r'^в користувача "(?P<name>[^"]*)" Telegram не підключено$'))
def telegram_disconnected(world: World, name: str) -> None:
    world.followups.connect_telegram(world.actors[name], None)


@bdd_given(rx(r'^в користувача "(?P<name>[^"]*)" follow-up вимкнено$'))
def followup_disabled(world: World, name: str) -> None:
    world.followups.connect_telegram(
        world.actors[name], world.chats[name], enabled=False
    )


@bdd_given(
    rx(
        r'^я (?:подався|подалась) на вакансію "(?P<title>[^"]*)" в "(?P<company>[^"]*)" датою "(?P<day>[^"]*)"$'
    )
)
def applied(world: World, title: str, company: str, day: str) -> None:
    world.followups.apply(world.actor, title, company, day)


@bdd_given(
    rx(r'^я перевів подачу на вакансію (?P<job>\d+) у статус "(?P<status>[^"]*)"$')
)
def moved(world: World, job: str, status: str) -> None:
    world.core.move(world.actor, int(job), status)


# --- дії автоматизації -----------------------------------------------------------------------


def request_listing(world: World) -> None:
    world.attempt(lambda: None)
    world.listing = world.core.portal.call(world.followups.followups.due)
    for group in world.listing:
        for item in group.items:
            world.action_ids[(group.chat_id, item.job_number)] = item.action_id


@bdd_given(rx(r"^автоматизація запитує список нагадувань$"))
@bdd_when(rx(r"^автоматизація запитує список нагадувань$"))
def ask_due(world: World) -> None:
    request_listing(world)


def mark_sent(world: World, *action_ids: str) -> None:
    world.attempt(
        lambda: world.core.portal.call(
            world.followups.followups.mark_sent, list(action_ids)
        )
    )


@bdd_given(rx(r"^автоматизація позначає надісланим нагадування вакансії (?P<job>\d+)$"))
def sent_given(world: World, job: str) -> None:
    mark_sent(world, world.action_id(int(job)))
    assert world.error is None, world.error


@bdd_when(rx(r"^автоматизація позначає надісланим нагадування вакансії (?P<job>\d+)$"))
def sent_when(world: World, job: str) -> None:
    mark_sent(world, world.action_id(int(job)))


@bdd_when(
    rx(
        r'^автоматизація позначає надісланими нагадування вакансії (?P<job>\d+) і невідомий "(?P<bad>[^"]*)"$'
    )
)
def sent_with_unknown(world: World, job: str, bad: str) -> None:
    mark_sent(world, world.action_id(int(job)), bad)


def run_action(world: World, action_id: str, action: str) -> None:
    world.attempt(
        lambda: world.core.portal.call(world.followups.followups.act, action_id, action)
    )


@bdd_given(
    rx(
        r'^автоматизація виконує дію "(?P<action>[^"]*)" для нагадування вакансії (?P<job>\d+)$'
    )
)
def act_given(world: World, action: str, job: str) -> None:
    run_action(world, world.action_id(int(job)), action)
    assert world.error is None, world.error


@bdd_when(
    rx(
        r'^автоматизація виконує дію "(?P<action>[^"]*)" для нагадування вакансії (?P<job>\d+)$'
    )
)
def act_when(world: World, action: str, job: str) -> None:
    run_action(world, world.action_id(int(job)), action)


@bdd_when(
    rx(r'^автоматизація виконує дію "(?P<action>[^"]*)" для невідомого action_id$')
)
def act_unknown(world: World, action: str) -> None:
    run_action(world, "unknown-action-id", action)


# --- перевірки -----------------------------------------------------------------------------


@bdd_then(rx(r"^список нагадувань порожній$"))
def list_is_empty(world: World) -> None:
    assert world.listing == ()


@bdd_then(rx(r'^у списку для чату (?P<chat>\d+) є вакансії: "(?P<jobs>[^"]*)"$'))
def list_has_jobs(world: World, chat: str, jobs: str) -> None:
    assert sorted(world.items(int(chat))) == numbers(jobs)


@bdd_then(rx(r"^у списку є лише чат (?P<chat>\d+)$"))
def list_has_only_chat(world: World, chat: str) -> None:
    assert [group.chat_id for group in world.listing] == [int(chat)]


@bdd_then(
    rx(
        r'^у списку для чату (?P<chat>\d+) вакансія (?P<job>\d+) має назву "(?P<title>[^"]*)",'
        r' компанію "(?P<company>[^"]*)", днів від подачі (?P<days>\d+)$'
    )
)
def item_fields(
    world: World, chat: str, job: str, title: str, company: str, days: str
) -> None:
    item = world.items(int(chat))[int(job)]
    assert (item.title, item.company, item.days_since_applied) == (
        title,
        company,
        int(days),
    )


@bdd_then(
    rx(
        r'^у списку для чату (?P<chat>\d+) вакансія (?P<job>\d+) має посилання "(?P<url>[^"]*)"$'
    )
)
def item_url(world: World, chat: str, job: str, url: str) -> None:
    assert world.items(int(chat))[int(job)].job_url == url
    assert url.startswith(WEB)


@bdd_then(
    rx(
        r"^у списку для чату (?P<chat>\d+) вакансії (?P<a>\d+) і (?P<b>\d+) мають різні action_id$"
    )
)
def distinct_action_ids(world: World, chat: str, a: str, b: str) -> None:
    items = world.items(int(chat))
    assert items[int(a)].action_id != items[int(b)].action_id


@bdd_then(rx(r"^лічильник нагадувань вакансії (?P<job>\d+) — (?P<count>\d+)$"))
def reminders_count(world: World, job: str, count: str) -> None:
    assert world.followups.state(world.actor, int(job)).reminders_sent == int(count)


@bdd_then(
    rx(r'^час останнього надсилання вакансії (?P<job>\d+) — "(?P<moment>[^"]*)"$')
)
def last_sent_at(world: World, job: str, moment: str) -> None:
    last = world.followups.state(world.actor, int(job)).last_sent_at
    assert last is not None
    assert local_minute(last) == moment


@bdd_then(rx(r'^статус подачі вакансії (?P<job>\d+) — "(?P<status>[^"]*)"$'))
def application_status(world: World, job: str, status: str) -> None:
    found = world.core.application(world.actor, int(job))
    assert found is not None
    assert found.status.value == status


@bdd_then(rx(r"^дія вдалася$"))
def action_succeeded(world: World) -> None:
    assert world.error is None, world.error
    assert world.succeeded


@bdd_then(rx(r'^отримую помилку "(?P<code>[^"]*)"$'))
def error_code(world: World, code: str) -> None:
    assert world.error is not None, "помилки не було"
    assert world.error.code == code


@bdd_then(rx(r'^отримую помилку "(?P<code>[^"]*)" для поля "(?P<field>[^"]*)"$'))
def error_field(world: World, code: str, field: str) -> None:
    assert world.error is not None, "помилки не було"
    assert world.error.code == code
    if isinstance(world.error, InvalidFields):
        assert field in {problem.field for problem in world.error.problems}
    else:
        assert getattr(world.error, "field", None) == field
