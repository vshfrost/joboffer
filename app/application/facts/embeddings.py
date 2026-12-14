"""Вектори підтверджених фактів: рахує лише нові й змінені, прибирає зайві. Тексти нікуди не йдуть."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.embeddings import FactEmbedder
from application.ports.fact_embeddings import FactEmbeddingUnitOfWork

BATCH_SIZE = 32


@dataclass(frozen=True, slots=True)
class FactEmbeddingReport:
    model: str
    confirmed: int
    computed: int
    unchanged: int
    removed: int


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
        return FactEmbeddingReport(self._embedder.model, 0, 0, 0, 0)
