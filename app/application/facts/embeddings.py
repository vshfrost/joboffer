"""Вектори підтверджених фактів: рахує лише нові й змінені, прибирає зайві. Тексти нікуди не йдуть."""

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from application.ports.embeddings import EmbeddingError, FactEmbedder
from application.ports.fact_embeddings import (
    EmbeddableFact,
    FactEmbeddingUnitOfWork,
    NewEmbedding,
)

BATCH_SIZE = 32


@dataclass(frozen=True, slots=True)
class FactEmbeddingReport:
    model: str
    confirmed: int
    computed: int
    unchanged: int
    removed: int


def text_digest(text: str) -> str:
    """Відбиток точного тексту: змінений хоч на літеру факт має новий вектор."""
    return hashlib.sha256(text.encode()).hexdigest()


class FactEmbeddingUseCases:
    def __init__(
        self,
        unit_of_work: Callable[[], FactEmbeddingUnitOfWork],
        embedder: FactEmbedder,
        batch_size: int = BATCH_SIZE,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._embedder = embedder
        self._batch_size = batch_size

    async def refresh(self) -> FactEmbeddingReport:
        """Після прогону вектор є в кожного підтвердженого факту й лише в нього. Вектор, порахований
        іншою моделлю чи з іншого тексту, рахується заново. Партії зберігаються по одній: збій
        моделі лишає вже збережене, а наступний прогін дорахує решту (`EmbeddingError`)."""
        model = self._embedder.model
        async with self._unit_of_work() as tx:
            removed = await tx.fact_embeddings.remove_unconfirmed()
            await tx.commit()
            confirmed = await tx.fact_embeddings.confirmed()
        pending = [fact for fact in confirmed if _is_stale(fact, model)]
        for start in range(0, len(pending), self._batch_size):
            await self._embed_batch(model, pending[start : start + self._batch_size])
        return FactEmbeddingReport(
            model=model,
            confirmed=len(confirmed),
            computed=len(pending),
            unchanged=len(confirmed) - len(pending),
            removed=removed,
        )

    async def _embed_batch(self, model: str, batch: list[EmbeddableFact]) -> None:
        vectors = await asyncio.to_thread(
            self._embedder.embed, [fact.text for fact in batch]
        )
        if len(vectors) != len(batch):
            raise EmbeddingError(
                "модель повернула не стільки векторів, скільки текстів"
            )
        async with self._unit_of_work() as tx:
            await tx.fact_embeddings.save(
                model,
                [
                    NewEmbedding(fact.id, text_digest(fact.text), vector)
                    for fact, vector in zip(batch, vectors, strict=True)
                ],
            )
            await tx.commit()


def _is_stale(fact: EmbeddableFact, model: str) -> bool:
    return fact.stored_model != model or fact.stored_text_digest != text_digest(
        fact.text
    )
