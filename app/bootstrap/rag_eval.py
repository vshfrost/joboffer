"""Оцінка пошуку фактів: `python -m bootstrap.rag_eval <файл-еталон.json>`.

Файл-еталон — JSON з `requirements` (`id`, `text`, `correct_facts`) і `facts` (`id`, `text`).
Пошук — словник синонімів (`domain.triage.terms`); мережі й LLM нема. Виводить лише номери й числа:
тексти вимог і фактів у звіт не потрапляють. Код виходу 0 — звіт надруковано, 2 — файл не прочитано
чи зламаний (причина в stderr).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from domain.retrieval_eval.dataset import EvalFileError, parse_eval_set
from domain.retrieval_eval.report import evaluate, render_report

EXIT_BAD_FILE = 2


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m bootstrap.rag_eval",
        description="Показати recall@5, recall@10 і precision@5 пошуку фактів за файлом-еталоном.",
    )
    parser.add_argument("file", type=Path, help="файл-еталон (JSON)")
    args = parser.parse_args(argv)
    try:
        raw = args.file.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        sys.stderr.write(f"Помилка: не вдалося прочитати файл {args.file.name}.\n")
        return EXIT_BAD_FILE
    try:
        report = evaluate(parse_eval_set(raw))
    except EvalFileError as error:
        sys.stderr.write(f"Помилка у файлі-еталоні: {error}.\n")
        return EXIT_BAD_FILE
    sys.stdout.write(render_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
