"""Порт векторів фактів: один вектор на підтверджений факт, порахований однією моделлю."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from domain.facts.ids import FactId


@dataclass(frozen=True, slots=True)
class EmbeddableFact:
    """Підтверджений факт і те, з чого порахований його збережений вектор (None — вектора нема)."""

    id: FactId
    text: str
    stored_model: str | None
    stored_text_digest: str | None


@dataclass(frozen=True, slots=True)
class NewEmbedding:
    fact_id: FactId
    text_digest: str
    vector: list[float]


class FactEmbeddingRepository(Protocol):
    async def remove_unconfirmed(self) -> int:
        """Прибирає вектори фактів, що перестали бути підтвердженими; скільки прибрано."""
        ...

    async def confirmed(self) -> list[EmbeddableFact]:
        """Підтверджені факти всіх користувачів зі станом їхніх векторів."""
        ...

    async def save(self, model: str, items: Sequence[NewEmbedding]) -> None:
        """Записує вектори замість попередніх; факт, що зник чи втратив підтвердження, пропускає."""
        ...


class FactEmbeddingUnitOfWork(UnitOfWork, Protocol):
    @property
    def fact_embeddings(self) -> FactEmbeddingRepository: ...
