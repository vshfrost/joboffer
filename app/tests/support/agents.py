"""In-memory адаптер списку агентів для core-тестів: агент «підключений», поки живий його грант
(не відкликаний і не прострочений) — те саме правило, що й у Postgres (`Grants.has_live`)."""

from dataclasses import dataclass, field
from datetime import datetime
from types import TracebackType
from typing import Self

from domain.agents.agent import UserAgent
from domain.identity.ids import UserId


@dataclass
class AgentStore:
    """Агенти й строк дії гранту кожного (`None` — грант відкликано)."""

    agents: list[tuple[UserAgent, datetime | None]] = field(default_factory=list)


class InMemoryUserAgents:
    def __init__(self, store: AgentStore) -> None:
        self._s = store

    async def connected(self, user_id: UserId, now: datetime) -> list[UserAgent]:
        live = [
            agent
            for agent, expires_at in self._s.agents
            if agent.user_id == user_id
            and agent.grant_id is not None
            and expires_at is not None
            and now < expires_at
        ]
        return sorted(live, key=lambda agent: agent.created_at)


class InMemoryAgentsUnitOfWork:
    def __init__(self, store: AgentStore) -> None:
        self._store = store

    @property
    def user_agents(self) -> InMemoryUserAgents:
        return InMemoryUserAgents(self._store)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        return None
