"""Оцінка пошуку по файлу-еталону й звіт, у якому лише номери й числа."""

from dataclasses import dataclass

from domain.retrieval_eval.dataset import EvalSet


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
    return EvalReport((), ())


def render_report(report: EvalReport) -> str:
    return ""
