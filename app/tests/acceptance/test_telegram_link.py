"""Кроки для features/telegram_link.feature: use cases прив'язки Telegram + follow-up на справжньому Postgres.

Користувачі — «Богдан» і «Наталя». Код у кроках — це те, що видав `SequentialTokens` (`token-1`, `token-2`, …).
Бот і n8n тут грає сам тест: він викликає `link(code, chat_id, username)` так, як це робить маршрут автоматизації.
"""

import hashlib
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
from application.contracts.telegram import LinkCodeData
from domain.followups.telegram import TelegramStatus
from domain.shared.errors import DomainError
from domain.shared.local_time import MADRID, local_minute
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.applications import ApplicationWorld
from tests.support.clock import FakeClock
from tests.support.database import Database
from tests.support.followups import FollowupWorld
from tests.support.ids import SequentialIds
from tests.support.telegram import TelegramWorld

scenarios("features/telegram_link.feature")


def rx(pattern: str) -> Any:
    return parsers.re(pattern)


class World:
    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
        db: Database,
    ) -> None:
        self.core = ApplicationWorld(portal, clock, ids, uow_factory)
        self.followups = FollowupWorld(self.core)
        self.telegram = TelegramWorld(self.followups)
        self.db = db
        self.actors = {"Богдан": self.core.alice, "Наталя": self.core.bob}
        self.actor: Actor = self.core.alice
        self.code: LinkCodeData | None = None
        self.error: DomainError | None = None
        self.succeeded = False

    def attempt(self, call: Callable[[], Any]) -> None:
        self.error = None
        self.succeeded = False
        try:
            call()
        except DomainError as error:
            self.error = error
        else:
            self.succeeded = True

    def chats_in_due_list(self) -> list[int]:
        found = self.core.portal.call(self.followups.followups.due)
        return [group.chat_id for group in found]


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
    db: Database,
) -> World:
    return World(portal, clock, ids, uow_factory, db)


# --- передумови й дії ---------------------------------------------------------------------------


@bdd_given(rx(r'^я — користувач "(?P<name>[^"]*)"$'))
@bdd_given(rx(r'^я стаю користувачем "(?P<name>[^"]*)"$'))
@bdd_when(rx(r'^я стаю користувачем "(?P<name>[^"]*)"$'))
def become_user(world: World, name: str) -> None:
    world.actor = world.actors[name]


@bdd_given(rx(r'^за Мадридом зараз "(?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d)"$'))
def clock_is(world: World, moment: str) -> None:
    target = datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(tzinfo=MADRID)
    world.core.clock.advance(target - world.core.clock.now())


@bdd_given(rx(r'^бот "(?P<bot>[^"]*)" налаштований$'))
def bot_configured(world: World, bot: str) -> None:
    world.telegram.telegram = world.telegram.build(bot)


@bdd_given(rx(r"^бот не налаштований$"))
def bot_not_configured(world: World) -> None:
    world.telegram.telegram = world.telegram.build(None)


@bdd_given(
    rx(
        r'^я (?:подався|подалась) на вакансію "(?P<title>[^"]*)" в "(?P<company>[^"]*)" датою "(?P<day>[^"]*)"$'
    )
)
def applied(world: World, title: str, company: str, day: str) -> None:
    world.followups.apply(world.actor, title, company, day)


@bdd_given(rx(r"^минає (?P<minutes>\d+) хв$"))
@bdd_when(rx(r"^минає (?P<minutes>\d+) хв$"))
def minutes_pass(world: World, minutes: str) -> None:
    world.core.clock.advance(timedelta(minutes=int(minutes)))


@bdd_given(rx(r"^я прошу код прив'язки Telegram$"))
@bdd_when(rx(r"^я прошу код прив'язки Telegram$"))
def ask_code(world: World) -> None:
    world.attempt(
        lambda: setattr(world, "code", world.telegram.request_code(world.actor))
    )


def bot_brings(world: World, code: str, chat: int, username: str | None) -> None:
    world.attempt(lambda: world.telegram.link(code, chat, username))


@bdd_given(
    rx(
        r'^бот передає код "(?P<code>[^"]*)" з chat_id (?P<chat>\d+) і username "(?P<username>[^"]*)"$'
    )
)
@bdd_when(
    rx(
        r'^бот передає код "(?P<code>[^"]*)" з chat_id (?P<chat>\d+) і username "(?P<username>[^"]*)"$'
    )
)
def bot_brings_with_username(world: World, code: str, chat: str, username: str) -> None:
    bot_brings(world, code, int(chat), username)


@bdd_given(
    rx(r'^бот передає код "(?P<code>[^"]*)" з chat_id (?P<chat>\d+) без username$')
)
@bdd_when(
    rx(r'^бот передає код "(?P<code>[^"]*)" з chat_id (?P<chat>\d+) без username$')
)
def bot_brings_without_username(world: World, code: str, chat: str) -> None:
    bot_brings(world, code, int(chat), None)


@bdd_given(rx(r"^я відключаю Telegram$"))
@bdd_when(rx(r"^я відключаю Telegram$"))
def disconnect(world: World) -> None:
    world.attempt(lambda: world.telegram.disconnect(world.actor))


@bdd_given(rx(r"^я вимикаю follow-up$"))
@bdd_when(rx(r"^я вимикаю follow-up$"))
def turn_off(world: World) -> None:
    world.attempt(lambda: world.telegram.set_followups(world.actor, False))


@bdd_given(rx(r"^я вмикаю follow-up$"))
@bdd_when(rx(r"^я вмикаю follow-up$"))
def turn_on(world: World) -> None:
    world.attempt(lambda: world.telegram.set_followups(world.actor, True))


# --- перевірки ------------------------------------------------------------------------------


@bdd_then(rx(r"^дія вдалася$"))
def succeeded(world: World) -> None:
    assert world.error is None, world.error
    assert world.succeeded


@bdd_then(rx(r'^отримую помилку "(?P<code>[^"]*)"$'))
def error_code(world: World, code: str) -> None:
    assert world.error is not None, "помилки не було"
    assert world.error.code == code


@bdd_then(rx(r'^код дійсний до "(?P<moment>[^"]*)"$'))
def code_expires(world: World, moment: str) -> None:
    assert world.error is None, world.error
    assert world.code is not None
    assert local_minute(world.code.expires_at) == moment


@bdd_then(rx(r'^посилання на бота — "(?P<url>[^"]*)"$'))
def code_url(world: World, url: str) -> None:
    assert world.code is not None
    assert world.code.url == url


@bdd_then(rx(r'^у базі є sha256-дайджест коду "(?P<code>[^"]*)"$'))
def digest_stored(world: World, code: str) -> None:
    assert hashlib.sha256(code.encode()).hexdigest() in stored_text(world)


@bdd_then(rx(r'^коду "(?P<code>[^"]*)" у відкритому вигляді в базі нема$'))
def plain_code_absent(world: World, code: str) -> None:
    assert code not in stored_text(world)


def stored_text(world: World) -> str:
    """Усе, що лежить у таблицях бази, одним текстом: код не має бути ніде, а його дайджест має бути."""
    tables = [
        name
        for (name,) in world.db.rows(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        )
    ]
    dump = [
        str(row[0])
        for name in tables
        for row in world.db.rows(f'SELECT row_to_json(t)::text FROM "{name}" t')  # noqa: S608
    ]
    return "\n".join(dump)


@bdd_then(rx(r"^Telegram не підключено$"))
def not_connected(world: World) -> None:
    state = world.telegram.state(world.actor)
    assert state.status is TelegramStatus.NOT_CONNECTED
    assert state.username is None
    assert state.expires_at is None


@bdd_then(rx(r'^Telegram підключено як "(?P<username>[^"]*)"$'))
def connected_as(world: World, username: str) -> None:
    state = world.telegram.state(world.actor)
    assert state.status is TelegramStatus.CONNECTED
    assert state.username == username


@bdd_then(rx(r"^Telegram підключено без імені$"))
def connected_anonymously(world: World) -> None:
    state = world.telegram.state(world.actor)
    assert state.status is TelegramStatus.CONNECTED
    assert state.username is None


@bdd_then(rx(r'^код чекає до "(?P<moment>[^"]*)"$'))
def code_waits(world: World, moment: str) -> None:
    state = world.telegram.state(world.actor)
    assert state.status is TelegramStatus.PENDING
    assert state.expires_at is not None
    assert local_minute(state.expires_at) == moment
    assert state.username is None


@bdd_then(rx(r"^follow-up увімкнено$"))
def followup_on(world: World) -> None:
    assert world.telegram.state(world.actor).followups_enabled is True


@bdd_then(rx(r"^follow-up вимкнено$"))
def followup_off(world: World) -> None:
    assert world.telegram.state(world.actor).followups_enabled is False


@bdd_then(rx(r"^стан Telegram показує, що бот налаштований$"))
def state_bot_configured(world: World) -> None:
    assert world.telegram.state(world.actor).bot_configured is True


@bdd_then(rx(r"^стан Telegram показує, що бот не налаштований$"))
def state_bot_missing(world: World) -> None:
    assert world.telegram.state(world.actor).bot_configured is False


@bdd_then(rx(r"^у списку нагадувань є чат (?P<chat>\d+)$"))
def chat_in_list(world: World, chat: str) -> None:
    assert int(chat) in world.chats_in_due_list()


@bdd_then(rx(r"^у списку нагадувань нема чату (?P<chat>\d+)$"))
def chat_not_in_list(world: World, chat: str) -> None:
    assert int(chat) not in world.chats_in_due_list()
