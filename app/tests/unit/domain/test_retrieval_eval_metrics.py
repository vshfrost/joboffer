"""Метрики пошуку: recall@k і precision@k на відомому прикладі."""

import pytest

from domain.retrieval_eval.dataset import EvalFact, EvalRequirement, EvalSet
from domain.retrieval_eval.metrics import precision_at_k, recall_at_k
from domain.retrieval_eval.report import evaluate

RANKED = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
RELEVANT = {2, 6, 11, 20}


def test_recall_at_5_counts_correct_facts_in_top_5() -> None:
    assert recall_at_k(RANKED, RELEVANT, 5) == pytest.approx(0.25)


def test_recall_at_10_counts_correct_facts_in_top_10() -> None:
    assert recall_at_k(RANKED, RELEVANT, 10) == pytest.approx(0.5)


def test_precision_at_5_is_share_of_top_5_that_is_correct() -> None:
    assert precision_at_k(RANKED, RELEVANT, 5) == pytest.approx(0.2)


def test_precision_counts_missing_places_as_wrong() -> None:
    assert precision_at_k((6, 1), {6}, 5) == pytest.approx(0.2)


def test_nothing_found_gives_zero() -> None:
    assert recall_at_k((), {1}, 5) == 0.0
    assert precision_at_k((), {1}, 5) == 0.0


def _eval_set(correct_for_second: frozenset[int]) -> EvalSet:
    return EvalSet(
        requirements=(
            EvalRequirement(1, "Python", frozenset({1})),
            EvalRequirement(2, "Fluent English", correct_for_second),
        ),
        facts=(EvalFact(1, "Wrote Python services"), EvalFact(2, "Led a team")),
    )


def test_requirement_without_correct_fact_is_counted_separately() -> None:
    report = evaluate(_eval_set(frozenset()))
    assert report.without_answer == (2,)
    assert [score.requirement_id for score in report.scores] == [1]


def test_requirement_without_correct_fact_does_not_lower_recall() -> None:
    with_extra = evaluate(_eval_set(frozenset()))
    without_extra = evaluate(
        EvalSet(_eval_set(frozenset()).requirements[:1], _eval_set(frozenset()).facts)
    )
    assert with_extra.scores == without_extra.scores
    assert with_extra.scores[0].recall_at_5 == 1.0
