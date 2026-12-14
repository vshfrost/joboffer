"""FactEmbeddingRepository на Postgres: вектори лежать у `fact_embeddings`, по одному на факт."""

from collections.abc import Sequence

from sqlalchemy import Text, Uuid, cast, delete, func, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.fact_embeddings import EmbeddableFact, NewEmbedding
from domain.facts.ids import FactId
from infrastructure.db.facts.tables import FactEmbeddingRow, FactRow, Vector


class PostgresFactEmbeddings:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def remove_unconfirmed(self) -> int:
        result = await self._session.execute(
            delete(FactEmbeddingRow).where(
                FactEmbeddingRow.fact_id.in_(
                    select(FactRow.id).where(FactRow.confirmed.is_(False))
                )
            )
        )
        return int(getattr(result, "rowcount", 0) or 0)

    async def confirmed(self) -> list[EmbeddableFact]:
        rows = await self._session.execute(
            select(
                FactRow.id,
                FactRow.text,
                FactEmbeddingRow.model,
                FactEmbeddingRow.text_digest,
            )
            .outerjoin(FactEmbeddingRow, FactEmbeddingRow.fact_id == FactRow.id)
            .where(FactRow.confirmed.is_(True))
            .order_by(FactRow.user_id, FactRow.fact_number)
        )
        return [
            EmbeddableFact(FactId(fact_id), text, model, digest)
            for fact_id, text, model, digest in rows
        ]

    async def save(self, model: str, items: Sequence[NewEmbedding]) -> None:
        for item in items:
            # INSERT … SELECT: факт, що зник чи втратив підтвердження після читання, рядка не дає.
            values = (
                select(
                    literal(item.fact_id.value, Uuid()),
                    literal(model, Text()),
                    literal(item.text_digest, Text()),
                    cast(literal(item.vector, Vector()), Vector()),
                    func.now(),
                )
                .select_from(FactRow)
                .where(FactRow.id == item.fact_id.value, FactRow.confirmed.is_(True))
            )
            insert = pg_insert(FactEmbeddingRow).from_select(
                ["fact_id", "model", "text_digest", "embedding", "created_at"], values
            )
            await self._session.execute(
                insert.on_conflict_do_update(
                    index_elements=[FactEmbeddingRow.fact_id],
                    set_={
                        "model": insert.excluded.model,
                        "text_digest": insert.excluded.text_digest,
                        "embedding": insert.excluded.embedding,
                        "created_at": insert.excluded.created_at,
                    },
                )
            )
