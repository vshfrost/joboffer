"""Кроки для features/agents_classification.feature і features/agents_list.feature: вид агента
за DCR-клієнтом (чиста функція) і список підключених агентів (use case + Postgres).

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
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.clock import FakeClock
from tests.support.database import Database
from tests.support.ids import SequentialIds
from tests.support.users import create_user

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
        self.identity: AgentIdentity | None = None
        self.users: dict[str, UserId] = {}
        self.me = ""
        self.listed: tuple[AgentData, ...] = ()
        self.agents = AgentUseCases(uow_factory, clock)

    def user(self, name: str) -> UserId:
        if name not in self.users:
            user_id = UserId(self.ids.new())
            create_user(self.portal, self.uow_factory, user_id, name, self.clock.now())
            self.users[name] = user_id
        return self.users[name]

    def connect(
        self, owner: str, name: str, kind: str, grant_minutes: int | None
    ) -> None:
        """Агент із грантом, що діє `grant_minutes` хвилин (строк refresh-токена); None — грант відкликано."""
        now = self.clock.now()
        user_id = self.user(owner)
        client_id = ClientId(self.ids.new())
        grant_id = GrantId(self.ids.new())
        agent = UserAgent(
            id=AgentId(self.ids.new()),
            user_id=user_id,
            client_id=client_id,
            grant_id=grant_id,
            kind=AgentKind(kind),
            name=name,
            created_at=now,
        )
        revoked = grant_minutes is None
        expires = now + timedelta(minutes=0 if grant_minutes is None else grant_minutes)
        self.db.execute(
            "INSERT INTO oauth_clients (id, redirect_uris, registration) "
            "VALUES (:client, '[]', '{}')",
            client=client_id.value,
        )
        self.db.execute(
            "INSERT INTO oauth_grants (id, user_id, client_id, resource, created_at, revoked_at) "
            "VALUES (:grant, :user, :client, 'mcp', :now, :revoked)",
            grant=grant_id.value,
            user=user_id.value,
            client=client_id.value,
            now=now,
            revoked=now if revoked else None,
        )
        self.db.execute(
            "INSERT INTO oauth_tokens (digest, grant_id, kind, expires_at) "
            "VALUES (:digest, :grant, 'refresh', :expires)",
            digest=f"{grant_id.value.int:064x}",
            grant=grant_id.value,
            expires=expires,
        )

        async def save() -> None:
            async with self.uow_factory() as uow:
                await uow.user_agents.upsert(agent)
                await uow.commit()

        self.portal.call(save)


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
    db: Database,
) -> World:
    return World(portal, clock, ids, uow_factory, db)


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
