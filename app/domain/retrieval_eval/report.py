"""Оцінка пошуку по файлу-еталону й звіт, у якому лише номери й числа."""

from dataclasses import dataclass

from domain.retrieval_eval.dataset import EvalSet
from domain.retrieval_eval.metrics import precision_at_k, recall_at_k
from domain.retrieval_eval.retriever import rank_facts

SMALL_K = 5
LARGE_K = 10


@dataclass(frozen=True, slots=True)
class RequirementScore:
    requirement_id: int
    recall_at_5: float
    recall_at_10: float
    precision_at_5: float


@dataclass(frozen=True, slots=True)
class EvalReport:
    scores: tuple[RequirementScore, ...]
    without_answer: tuple[int, ...]
    """Номери вимог без жодного правильного факту: у середні не входять."""


def evaluate(eval_set: EvalSet) -> EvalReport:
    scores: list[RequirementScore] = []
    without_answer: list[int] = []
    for requirement in eval_set.requirements:
        if not requirement.correct_facts:
            without_answer.append(requirement.id)
            continue
        ranked = rank_facts(requirement.text, eval_set.facts)
        correct = requirement.correct_facts
        scores.append(
            RequirementScore(
                requirement.id,
                recall_at_k(ranked, correct, SMALL_K),
                recall_at_k(ranked, correct, LARGE_K),
                precision_at_k(ranked, correct, SMALL_K),
            )
        )
    return EvalReport(tuple(scores), tuple(without_answer))


def _numbers(recall_5: float, recall_10: float, precision_5: float) -> str:
    return f"recall@5={recall_5:.3f} recall@10={recall_10:.3f} precision@5={precision_5:.3f}"


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def render_report(report: EvalReport) -> str:
    """По рядку на вимогу, підсумок і середні; текстів вимог і фактів нема."""
    lines = [
        f"Вимога {s.requirement_id}: "
        + _numbers(s.recall_at_5, s.recall_at_10, s.precision_at_5)
        for s in report.scores
    ]
    lines += [
        f"Вимога {number}: без правильного факту" for number in report.without_answer
    ]
    lines.sort(key=_line_number)
    lines.append(
        f"Разом: вимог {len(report.scores) + len(report.without_answer)}, "
        f"з правильним фактом {len(report.scores)}, "
        f"без правильного факту {len(report.without_answer)}"
    )
    lines.append(
        "Середнє: "
        + _numbers(
            _mean([s.recall_at_5 for s in report.scores]),
            _mean([s.recall_at_10 for s in report.scores]),
            _mean([s.precision_at_5 for s in report.scores]),
        )
    )
    return "\n".join(lines) + "\n"


def _line_number(line: str) -> int:
    return int(line.split(":", 1)[0].removeprefix("Вимога "))
