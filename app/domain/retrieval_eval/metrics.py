"""Метрики пошуку: частка знайдених правильних фактів і частка правильних серед перших k."""

from collections.abc import Collection, Sequence


def recall_at_k(ranked: Sequence[int], relevant: Collection[int], k: int) -> float:
    """Яка частка правильних фактів є серед перших `k` знайдених."""
    return 0.0


def precision_at_k(ranked: Sequence[int], relevant: Collection[int], k: int) -> float:
    """Яка частка перших `k` місць зайнята правильними фактами (знайдено менше за `k` — решта місць хибні)."""
    return 0.0
