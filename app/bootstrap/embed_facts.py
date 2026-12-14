"""Вектори підтверджених фактів: `python -m bootstrap.embed_facts` (заглушка до реалізації)."""

from collections.abc import Awaitable, Callable

from application.facts.embeddings import FactEmbeddingReport


def render_summary(
    report: FactEmbeddingReport, seconds: float, peak_memory_mb: float
) -> str:
    return ""


async def run(refresh: Callable[[], Awaitable[FactEmbeddingReport]]) -> int:
    await refresh()
    return 0
