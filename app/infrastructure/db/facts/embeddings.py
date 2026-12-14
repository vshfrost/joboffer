"""FactEmbeddingRepository на Postgres (заглушка до реалізації)."""

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.fact_embeddings import EmbeddableFact, NewEmbedding


class PostgresFactEmbeddings:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def remove_unconfirmed(self) -> int:
        raise NotImplementedError

    async def confirmed(self) -> list[EmbeddableFact]:
        raise NotImplementedError

    async def save(self, model: str, items: Sequence[NewEmbedding]) -> None:
        raise NotImplementedError
