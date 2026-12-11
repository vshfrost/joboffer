"""Файл-еталон: вимоги, факти й правильні відповіді (які факти закривають яку вимогу)."""

from dataclasses import dataclass


class EvalFileError(ValueError):
    """Файл-еталон зламаний; текст помилки називає місце, але не цитує вміст."""


@dataclass(frozen=True, slots=True)
class EvalRequirement:
    id: int
    text: str
    correct_facts: frozenset[int]


@dataclass(frozen=True, slots=True)
class EvalFact:
    id: int
    text: str


@dataclass(frozen=True, slots=True)
class EvalSet:
    requirements: tuple[EvalRequirement, ...]
    facts: tuple[EvalFact, ...]


def parse_eval_set(raw: str) -> EvalSet:
    """JSON → `EvalSet`; будь-яка вада → `EvalFileError`."""
    return EvalSet((), ())
