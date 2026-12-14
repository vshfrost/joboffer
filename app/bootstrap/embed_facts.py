"""Вектори підтверджених фактів: `python -m bootstrap.embed_facts`.

Рахує локальною моделлю вектори нових і змінених підтверджених фактів усіх користувачів, прибирає вектори
видалених і непідтверджених; незмінені не чіпає. Модель лежить в образі, мережа не потрібна. Виводить
модель, лічильники, час і пік пам'яті — без текстів фактів. Код виходу 0 — готово, 1 — збій моделі
(факти не зачеплено, вже збережені вектори лишаються).
"""

import asyncio
import resource
import sys
import time
from collections.abc import Awaitable, Callable

from application.facts.embeddings import FactEmbeddingReport, FactEmbeddingUseCases
from application.ports.embeddings import EmbeddingError
from bootstrap.settings import Settings
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.embeddings.fastembed import FastembedEmbedder

EXIT_MODEL_FAILED = 1
KILOBYTES_IN_MEGABYTE = 1024


def render_summary(
    report: FactEmbeddingReport, seconds: float, peak_memory_mb: float
) -> str:
    return (
        f"Модель: {report.model}\n"
        f"Підтверджених фактів: {report.confirmed}, пораховано: {report.computed}, "
        f"без змін: {report.unchanged}, вектор прибрано: {report.removed}\n"
        f"Час: {seconds:.1f} с, пік пам'яті: {peak_memory_mb:.0f} МБ\n"
    )


def _peak_memory_mb() -> float:
    # Linux: ru_maxrss у кілобайтах.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / KILOBYTES_IN_MEGABYTE


async def run(refresh: Callable[[], Awaitable[FactEmbeddingReport]]) -> int:
    started = time.monotonic()
    try:
        report = await refresh()
    except EmbeddingError as error:
        sys.stderr.write(f"Помилка моделі: {error}\n")
        return EXIT_MODEL_FAILED
    sys.stdout.write(
        render_summary(report, time.monotonic() - started, _peak_memory_mb())
    )
    return 0


async def _run(settings: Settings) -> int:
    engine = create_engine(settings.database_url.get_secret_value())
    try:
        use_cases = FactEmbeddingUseCases(
            unit_of_work_factory(engine),
            FastembedEmbedder(settings.embedding_model_dir),
        )
        return await run(use_cases.refresh)
    finally:
        await engine.dispose()


def main() -> None:
    code = asyncio.run(_run(Settings()))
    if code:
        raise SystemExit(code)


if __name__ == "__main__":
    main()
