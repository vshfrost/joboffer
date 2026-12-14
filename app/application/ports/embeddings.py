"""Порт локальної моделі ембедингів: текст у вектор без мережі й зовнішніх сервісів."""

from collections.abc import Sequence
from typing import Protocol


class EmbeddingError(Exception):
    """Модель не завантажилась чи не змогла порахувати вектори. Повідомлення без текстів фактів."""


class FactEmbedder(Protocol):
    @property
    def model(self) -> str:
        """Назва моделі: вектори різних моделей не змішуються."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Вектор на кожен текст, у тому ж порядку. Блокує потік (CPU); збій — `EmbeddingError`."""
        ...
