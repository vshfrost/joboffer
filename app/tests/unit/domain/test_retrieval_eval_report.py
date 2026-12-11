"""Читання файлу-еталону, пошук за синонімами й звіт лише з номерів і чисел."""

import json
import re

import pytest

from domain.retrieval_eval.dataset import EvalFact, EvalFileError, parse_eval_set
from domain.retrieval_eval.report import evaluate, render_report
from domain.retrieval_eval.retriever import rank_facts

VALID = {
    "requirements": [
        {"id": 1, "text": "Python", "correct_facts": [7]},
        {"id": 2, "text": "English"},
    ],
    "facts": [{"id": 7, "text": "Wrote Python code"}],
}

SECRET_TEXTS = ("Quokka", "Zebrafish")


def test_valid_file_is_parsed() -> None:
    result = parse_eval_set(json.dumps(VALID))
    assert [r.id for r in result.requirements] == [1, 2]
    assert result.requirements[0].correct_facts == frozenset({7})
    assert result.requirements[1].correct_facts == frozenset()
    assert [f.id for f in result.facts] == [7]


@pytest.mark.parametrize(
    ("raw", "place"),
    [
        ("{not json", "JSON"),
        ("[]", "корінь"),
        (json.dumps({"facts": VALID["facts"]}), "requirements"),
        (json.dumps({"requirements": VALID["requirements"]}), "facts"),
        (
            json.dumps({**VALID, "requirements": [{"text": "Python"}]}),
            "requirements[0].id",
        ),
        (
            json.dumps({**VALID, "requirements": [{"id": 1, "text": ""}]}),
            "requirements[0].text",
        ),
        (
            json.dumps(
                {
                    **VALID,
                    "requirements": [{"id": 1, "text": "x", "correct_facts": [99]}],
                }
            ),
            "requirements[0].correct_facts",
        ),
        (
            json.dumps({**VALID, "facts": [VALID["facts"][0], VALID["facts"][0]]}),
            "facts[1].id",
        ),
    ],
)
def test_broken_file_gives_clear_error(raw: str, place: str) -> None:
    with pytest.raises(EvalFileError, match=re.escape(place)):
        parse_eval_set(raw)


def test_error_does_not_quote_file_content() -> None:
    raw = json.dumps(
        {
            "requirements": [{"id": 1, "text": "Quokka", "correct_facts": [99]}],
            "facts": [{"id": 1, "text": "Zebrafish"}],
        }
    )
    with pytest.raises(EvalFileError) as caught:
        parse_eval_set(raw)
    assert not any(secret in str(caught.value) for secret in SECRET_TEXTS)


def test_facts_sharing_more_terms_rank_higher_and_unrelated_are_dropped() -> None:
    facts = [
        EvalFact(1, "Led a team"),
        EvalFact(2, "Used Python"),
        EvalFact(3, "Python and Django services"),
    ]
    assert rank_facts("Python and Django", facts) == (3, 2)


def test_equal_scores_keep_file_order() -> None:
    facts = [EvalFact(5, "Python"), EvalFact(2, "Python")]
    assert rank_facts("Python", facts) == (5, 2)


def test_report_has_only_numbers() -> None:
    raw = json.dumps(
        {
            "requirements": [
                {"id": 1, "text": "Python Quokka", "correct_facts": [1]},
                {"id": 2, "text": "Zebrafish"},
            ],
            "facts": [{"id": 1, "text": "Python Zebrafish"}],
        }
    )
    text = render_report(evaluate(parse_eval_set(raw)))
    assert not any(secret in text for secret in SECRET_TEXTS)
    assert "Python" not in text
    assert "Вимога 1: recall@5=1.000 recall@10=1.000 precision@5=0.200" in text
    assert "Вимога 2: без правильного факту" in text


def test_report_summary_averages_only_requirements_with_answers() -> None:
    raw = json.dumps(
        {
            "requirements": [
                {"id": 1, "text": "Python", "correct_facts": [1]},
                {"id": 2, "text": "Kafka", "correct_facts": [2]},
                {"id": 3, "text": "English"},
            ],
            "facts": [{"id": 1, "text": "Python"}, {"id": 2, "text": "Redis"}],
        }
    )
    text = render_report(evaluate(parse_eval_set(raw)))
    assert "Разом: вимог 3, з правильним фактом 2, без правильного факту 1" in text
    assert "Середнє: recall@5=0.500 recall@10=0.500 precision@5=0.100" in text
