"""Метрики пошуку: частка знайдених правильних фактів і частка правильних серед перших k."""

from collections.abc import Collection, Sequence


def _hits(ranked: Sequence[int], relevant: Collection[int], k: int) -> int:
    return len(set(ranked[:k]) & set(relevant))


def recall_at_k(ranked: Sequence[int], relevant: Collection[int], k: int) -> float:
    """Яка частка правильних фактів є серед перших `k` знайдених."""
    if not relevant:
        return 0.0
    return _hits(ranked, relevant, k) / len(set(relevant))


def precision_at_k(ranked: Sequence[int], relevant: Collection[int], k: int) -> float:
    """Яка частка перших `k` місць зайнята правильними фактами (знайдено менше за `k` — решта місць хибні)."""
    return _hits(ranked, relevant, k) / k
