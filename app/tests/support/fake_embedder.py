"""Фейкова модель ембедингів: детермінований вектор `[довжина тексту, зсув моделі]`, облік викликів."""

from collections.abc import Sequence

from application.ports.embeddings import EmbeddingError


class FakeEmbedder:
    def __init__(self, model: str = "model-a", offset: float = 1.0) -> None:
        self.model = model
        self.offset = offset
        self.fail_on: str | None = None
        self.embedded: list[str] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.fail_on is not None and self.fail_on in texts:
            raise EmbeddingError("модель не змогла порахувати вектори")
        self.embedded.extend(texts)
        return [[float(len(text)), self.offset] for text in texts]
