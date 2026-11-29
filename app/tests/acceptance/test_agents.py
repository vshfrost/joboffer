"""Кроки для features/agents_classification.feature і features/agents_list.feature: вид агента
за DCR-клієнтом (чиста функція) і список підключених агентів (use case + in-memory адаптер).

Позначки в таблицях: [BS] — зворотний слеш, [SP] — пробіл; «-» — без адрес."""

from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.agents.use_cases import AgentUseCases
from application.contracts.actor import Actor, Channel, Scope
from application.contracts.agents import AgentData
from domain.agents.agent import AgentIdentity, AgentKind, UserAgent
from domain.agents.classification import NAME_LIMIT, classify_agent
from domain.agents.ids import AgentId
from domain.identity.ids import GrantId, UserId
from domain.oauth.ids import ClientId
from tests.support.agents import AgentStore, InMemoryAgentsUnitOfWork
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds

scenarios("features/agents_classification.feature", "features/agents_list.feature")

CLIENT_ID = "client-42"
MARKS = {"[BS]": "\\", "[SP]": " "}
NAMES = {"(нема)": None, "(порожня)": "", "(пробіли)": "   "}


def decode(text: str) -> str:
    for mark, char in MARKS.items():
        text = text.replace(mark, char)
    return text


class World:
    def __init__(
        self, portal: BlockingPortal, clock: FakeClock, ids: SequentialIds
    ) -> None:
        self.portal = portal
        self.clock = clock
        self.ids = ids
        self.identity: AgentIdentity | None = None
        self.store = AgentStore()
        self.users: dict[str, UserId] = {}
        self.me = ""
        self.listed: tuple[AgentData, ...] = ()
        self.agents = AgentUseCases(lambda: InMemoryAgentsUnitOfWork(self.store), clock)

    def user(self, name: str) -> UserId:
        if name not in self.users:
            self.users[name] = UserId(self.ids.new())
        return self.users[name]

    def connect(
        self, owner: str, name: str, kind: str, grant_minutes: int | None
    ) -> None:
        now = self.clock.now()
        agent = UserAgent(
            id=AgentId(self.ids.new()),
            user_id=self.user(owner),
            client_id=ClientId(self.ids.new()),
            grant_id=None if grant_minutes is None else GrantId(self.ids.new()),
            kind=AgentKind(kind),
            name=name,
            created_at=now,
        )
        expires = (
            None if grant_minutes is None else now + timedelta(minutes=grant_minutes)
        )
        self.store.agents.append((agent, expires))


@pytest.fixture
def world(portal: BlockingPortal, clock: FakeClock, ids: SequentialIds) -> World:
    return World(portal, clock, ids)


# --- класифікація ------------------------------------------------------------------------------


def uris(text: str) -> tuple[str, ...]:
    return () if text == "-" else tuple(decode(text).split(";"))


@when(parsers.parse('клієнт "{name}" з адресами "{addresses}" підключається'))
def _classify(world: World, name: str, addresses: str) -> None:
    shown = NAMES[name] if name in NAMES else decode(name)
    world.identity = classify_agent(CLIENT_ID, shown, uris(addresses))


@when(parsers.parse('клієнт з назвою з {length:d} символів "{char}" підключається'))
def _classify_long(world: World, length: int, char: str) -> None:
    world.identity = classify_agent(CLIENT_ID, char * length, ("http://localhost/cb",))


@then(parsers.parse('агент має вид "{kind}" і назву "{name}"'))
def _identity(world: World, kind: str, name: str) -> None:
    assert world.identity == AgentIdentity(AgentKind(kind), name)


@then(parsers.parse("агент має назву з {length:d} символів"))
def _name_length(world: World, length: int) -> None:
    assert world.identity is not None
    assert len(world.identity.name) == length
    assert length <= NAME_LIMIT


# --- список ------------------------------------------------------------------------------------


@given(parsers.parse('я — користувач "{name}"'))
def _me(world: World, name: str) -> None:
    world.me = name
    world.user(name)


@given(
    parsers.parse(
        'я підключив агента "{name}" виду "{kind}" з грантом на {minutes:d} хв'
    )
)
def _connect_me(world: World, name: str, kind: str, minutes: int) -> None:
    world.connect(world.me, name, kind, minutes)


@given(parsers.parse('я підключив агента "{name}" виду "{kind}" з відкликаним грантом'))
def _connect_revoked(world: World, name: str, kind: str) -> None:
    world.connect(world.me, name, kind, None)


@given(
    parsers.parse(
        'користувач "{owner}" підключив агента "{name}" виду "{kind}" з грантом на {minutes:d} хв'
    )
)
def _connect_other(
    world: World, owner: str, name: str, kind: str, minutes: int
) -> None:
    world.connect(owner, name, kind, minutes)


@given(parsers.parse("минає {minutes:d} хв"))
def _time_passes(world: World, minutes: int) -> None:
    world.clock.advance(timedelta(minutes=minutes))


@when("я переглядаю агентів")
def _list(world: World) -> None:
    actor = Actor(
        user_id=world.user(world.me),
        channel=Channel.WEB,
        client_id="web",
        grant_id=None,
        scopes=frozenset(Scope),
        correlation_id="test",
    )
    world.listed = world.portal.call(world.agents.list_agents, actor)


@then(parsers.parse('агентів: "{expected}"'))
def _listed(world: World, expected: str) -> None:
    shown = ";".join(f"{agent.name}:{agent.kind}" for agent in world.listed)
    assert (shown or "-") == expected
