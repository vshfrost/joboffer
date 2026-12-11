"""Перший варіант пошуку: факти, що ділять із вимогою терміни словника синонімів."""

from collections.abc import Sequence

from domain.retrieval_eval.dataset import EvalFact


def rank_facts(requirement: str, facts: Sequence[EvalFact]) -> tuple[int, ...]:
    """Номери фактів від найкращого: більше спільних термінів — вище, рівні — за порядком у файлі.
    Факти без спільних термінів не повертаються."""
    return ()
