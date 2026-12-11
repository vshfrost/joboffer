"""Файл-еталон: вимоги, факти й правильні відповіді (які факти закривають яку вимогу)."""

import json
from dataclasses import dataclass
from typing import Any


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


def _items(root: dict[str, Any], key: str) -> list[Any]:
    items = root.get(key)
    if not isinstance(items, list) or not items:
        raise EvalFileError(f"{key}: потрібен непорожній список")
    return items


def _entry(item: Any, place: str) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise EvalFileError(f"{place}: потрібен обʼєкт")
    return item


def _int_id(value: Any, place: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise EvalFileError(f"{place}: потрібне ціле число")
    return value


def _text(entry: dict[str, Any], place: str) -> str:
    value = entry.get("text")
    if not isinstance(value, str) or not value.strip():
        raise EvalFileError(f"{place}.text: потрібен непорожній текст")
    return value


def _parse_facts(root: dict[str, Any]) -> tuple[EvalFact, ...]:
    facts: list[EvalFact] = []
    seen: set[int] = set()
    for index, item in enumerate(_items(root, "facts")):
        place = f"facts[{index}]"
        entry = _entry(item, place)
        fact_id = _int_id(entry.get("id"), f"{place}.id")
        if fact_id in seen:
            raise EvalFileError(f"{place}.id: номер повторюється")
        seen.add(fact_id)
        facts.append(EvalFact(fact_id, _text(entry, place)))
    return tuple(facts)


def _correct_facts(
    entry: dict[str, Any], place: str, fact_ids: set[int]
) -> frozenset[int]:
    raw = entry.get("correct_facts", [])
    if not isinstance(raw, list):
        raise EvalFileError(f"{place}.correct_facts: потрібен список номерів фактів")
    correct = frozenset(_int_id(value, f"{place}.correct_facts") for value in raw)
    if not correct <= fact_ids:
        raise EvalFileError(f"{place}.correct_facts: є номер, якого нема серед facts")
    return correct


def _parse_requirements(
    root: dict[str, Any], fact_ids: set[int]
) -> tuple[EvalRequirement, ...]:
    requirements: list[EvalRequirement] = []
    seen: set[int] = set()
    for index, item in enumerate(_items(root, "requirements")):
        place = f"requirements[{index}]"
        entry = _entry(item, place)
        requirement_id = _int_id(entry.get("id"), f"{place}.id")
        if requirement_id in seen:
            raise EvalFileError(f"{place}.id: номер повторюється")
        seen.add(requirement_id)
        requirements.append(
            EvalRequirement(
                requirement_id,
                _text(entry, place),
                _correct_facts(entry, place, fact_ids),
            )
        )
    return tuple(requirements)


def parse_eval_set(raw: str) -> EvalSet:
    """JSON → `EvalSet`; будь-яка вада → `EvalFileError`."""
    try:
        root = json.loads(raw)
    except json.JSONDecodeError as error:
        raise EvalFileError(
            f"файл не є коректним JSON (рядок {error.lineno}, стовпець {error.colno})"
        ) from None
    if not isinstance(root, dict):
        raise EvalFileError("корінь файлу має бути обʼєктом з requirements і facts")
    facts = _parse_facts(root)
    return EvalSet(_parse_requirements(root, {fact.id for fact in facts}), facts)
