"""Спільне для integration-тестів векторів фактів: додати факт, прочитати збережені вектори."""

from datetime import UTC, datetime
from uuid import UUID

from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.facts.embeddings import FactEmbeddingUseCases
from domain.facts.fact import FactKind, NewFact
from domain.facts.ids import FactId
from domain.identity.ids import UserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.fake_embedder import FakeEmbedder

NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)


class Facts:
    """Факти користувачів у БД: додати, змінити, підтвердити, видалити; вектори — за (користувач, номер)."""

    def __init__(
        self,
        portal: BlockingPortal,
        uow: UnitOfWorkFactory,
        engine: AsyncEngine,
    ) -> None:
        self._portal = portal
        self._uow = uow
        self._engine = engine
        self._next_id = 1

    def add(self, user: UserId, body: str, *, confirmed: bool = True) -> int:
        fact_id = FactId(UUID(int=0xFAC0_0000 + self._next_id))
        self._next_id += 1

        async def run() -> int:
            async with self._uow() as tx:
                await tx.facts.lock_additions(user)
                fact = await tx.facts.add(
                    user,
                    fact_id,
                    NewFact(kind=FactKind.SKILL, text=body, confirmed=confirmed),
                    NOW,
                )
                await tx.commit()
                return fact.number

        return self._portal.call(run)

    def edit(self, user: UserId, number: int, body: str) -> None:
        async def run() -> None:
            async with self._uow() as tx:
                await tx.facts.replace(
                    user, number, NewFact(kind=FactKind.SKILL, text=body), NOW
                )
                await tx.commit()

        self._portal.call(run)

    def confirm(self, user: UserId, number: int) -> None:
        async def run() -> None:
            async with self._uow() as tx:
                await tx.facts.confirm(user, [number], NOW)
                await tx.commit()

        self._portal.call(run)

    def delete(self, user: UserId, number: int) -> None:
        async def run() -> None:
            async with self._uow() as tx:
                await tx.facts.delete(user, number)
                await tx.commit()

        self._portal.call(run)

    def vectors(self) -> dict[tuple[UserId, int], tuple[str, str]]:
        """(користувач, номер факту) → (модель, вектор текстом `[1,2]`) для всіх збережених векторів."""

        async def run() -> dict[tuple[UserId, int], tuple[str, str]]:
            async with self._engine.connect() as conn:
                rows = await conn.execute(
                    text(
                        "SELECT f.user_id, f.fact_number, e.model, e.embedding::text "
                        "FROM fact_embeddings e JOIN facts f ON f.id = e.fact_id"
                    )
                )
                return {(UserId(r[0]), r[1]): (r[2], r[3]) for r in rows}

        return self._portal.call(run)


def refresh(
    portal: BlockingPortal, uow: UnitOfWorkFactory, embedder: FakeEmbedder
) -> None:
    portal.call(FactEmbeddingUseCases(uow, embedder).refresh)
