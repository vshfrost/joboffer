"""Вивід команди `bootstrap.embed_facts`: час і пік пам'яті, лічильники, жодних текстів фактів."""

import asyncio

import pytest

from application.facts.embeddings import FactEmbeddingReport
from application.ports.embeddings import EmbeddingError
from bootstrap.embed_facts import render_summary, run


def test_summary_shows_model_counts_time_and_peak_memory() -> None:
    report = FactEmbeddingReport(
        model="model-a", confirmed=12, computed=5, unchanged=7, removed=2
    )

    assert render_summary(report, seconds=3.456, peak_memory_mb=412.34) == (
        "Модель: model-a\n"
        "Підтверджених фактів: 12, пораховано: 5, без змін: 7, вектор прибрано: 2\n"
        "Час: 3.5 с, пік пам'яті: 412 МБ\n"
    )


async def _failing_refresh() -> FactEmbeddingReport:
    raise EmbeddingError("модель не знайдена в теці /opt/models")


def test_model_failure_exits_with_1_and_prints_only_the_reason(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = asyncio.run(run(_failing_refresh))

    out = capsys.readouterr()
    assert code == 1
    assert out.out == ""
    assert out.err == "Помилка моделі: модель не знайдена в теці /opt/models\n"
