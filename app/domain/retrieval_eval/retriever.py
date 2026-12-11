"""Перший варіант пошуку: факти, що ділять із вимогою терміни словника синонімів."""

from collections.abc import Sequence

from domain.retrieval_eval.dataset import EvalFact
from domain.triage.evidence import find_terms


def rank_facts(requirement: str, facts: Sequence[EvalFact]) -> tuple[int, ...]:
    """Номери фактів від найкращого: більше спільних термінів — вище, рівні — за порядком у файлі.
    Факти без спільних термінів не повертаються."""
    wanted = set(find_terms(requirement))
    scored = [(len(wanted & set(find_terms(fact.text))), fact.id) for fact in facts]
    # sorted стабільний: за рівної оцінки лишається порядок файлу.
    best_first = sorted((item for item in scored if item[0] > 0), key=lambda i: -i[0])
    return tuple(fact_id for _, fact_id in best_first)
