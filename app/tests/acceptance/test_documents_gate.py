"""Кроки для features/documents_gate.feature і features/documents_must_have.feature: гейт CV,
стеля покриття й покриття must-have — чисті правила домену, без IO.

Списки — через «;», порожній список — «-». Карта «слово=факти»: `Python=1,2;Kafka=3`; «немає» —
карти фактів нема взагалі (старий аналіз)."""

from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from domain.analysis.keywords import KeywordFacts
from domain.documents.gate import CvCeiling, CvGate, cv_ceiling, cv_gate
from domain.documents.lint import keyword_coverage
from domain.documents.must_have import (
    MustHaveCoverage,
    MustHaveEntry,
    MustHaveKind,
    must_have_coverage,
)

scenarios(
    "features/documents_gate.feature",
    "features/documents_must_have.feature",
)


def items(text: str) -> tuple[str, ...]:
    return () if text.strip() == "-" else tuple(text.split(";"))


def numbers(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in items(text.replace(",", ";")))


def shown(values: tuple[str, ...] | tuple[int, ...]) -> str:
    return ";".join(str(value) for value in values) or "-"


@dataclass
class World:
    keywords: tuple[str, ...] = ()
    cv_words: tuple[str, ...] = ()
    keyword_facts: tuple[KeywordFacts, ...] | None = ()
    live: tuple[int, ...] = ()
    requirements: tuple[str, ...] = ()
    entries: tuple[MustHaveEntry, ...] = ()
    cited: tuple[int, ...] = ()
    gate: CvGate | None = None
    ceiling: CvCeiling | None = None
    ceiling_asked: bool = False
    must_have: MustHaveCoverage | None = None
    extra: list[str] = field(default_factory=list)


@pytest.fixture
def world() -> World:
    return World()


@given(parsers.parse('слова вакансії "{words}"'))
def _keywords(world: World, words: str) -> None:
    world.keywords = items(words)


@given("слова вакансії — w000…w199 і в CV немає лише w000")
def _two_hundred(world: World) -> None:
    words = tuple(f"w{number:03d}" for number in range(200))
    world.keywords = words
    world.cv_words = words[1:]
    world.keyword_facts = tuple(KeywordFacts(word, (1,)) for word in words)
    world.live = (1,)


@given(parsers.parse('у CV є слова "{words}"'))
def _cv_words(world: World, words: str) -> None:
    world.cv_words = items(words)


@given(parsers.parse('слова підтверджені фактами "{mapping}"'))
def _map(world: World, mapping: str) -> None:
    if mapping == "немає":
        world.keyword_facts = None
        return
    world.keyword_facts = tuple(
        KeywordFacts(word, numbers(facts))
        for word, facts in (pair.split("=") for pair in items(mapping))
    )


@given(parsers.parse('підтверджені факти "{facts}"'))
def _live(world: World, facts: str) -> None:
    world.live = numbers(facts)


@when("перевіряється гейт")
def _check_gate(world: World) -> None:
    coverage = keyword_coverage(world.keywords, (" ".join(world.cv_words),))
    world.gate = cv_gate(coverage, world.keyword_facts, world.live)


@when("рахується стеля покриття")
def _check_ceiling(world: World) -> None:
    world.ceiling = cv_ceiling(world.keywords, world.keyword_facts, world.live)


def optional(value: int | None) -> str:
    return "-" if value is None else str(value)


@then(
    parsers.parse(
        'гейт: статус "{status}", докази "{evidence}", покриття "{coverage}", бракує "{missing}"'
    )
)
def _gate(
    world: World, status: str, evidence: str, coverage: str, missing: str
) -> None:
    assert world.gate is not None
    assert (
        world.gate.status.value,
        optional(world.gate.evidence_percent),
        optional(world.gate.coverage_percent),
        shown(world.gate.evidence_missing),
    ) == (status, evidence, coverage, missing)


@then(parsers.parse('стеля "{percent}", без факту "{unbacked}", ціль "{target}"'))
def _ceiling(world: World, percent: str, unbacked: str, target: str) -> None:
    ceiling = world.ceiling
    if percent == "-":
        assert ceiling is None
        return
    assert ceiling is not None
    assert (
        str(ceiling.percent),
        shown(ceiling.unbacked),
        "так" if ceiling.reaches_target else "ні",
    ) == (percent, unbacked, target)


# --- must-have ---------------------------------------------------------------------------------


@given(parsers.parse('вимоги вакансії "{text}"'))
def _requirements(world: World, text: str) -> None:
    world.requirements = items(text)


@given(parsers.parse('записи агента "{text}"'))
def _entries(world: World, text: str) -> None:
    parsed = []
    for record in items(text):
        item, kind, facts = record.split(":")
        parsed.append(MustHaveEntry(item, numbers(facts), MustHaveKind(kind)))
    world.entries = tuple(parsed)


@given(parsers.parse('CV спирається на факти "{facts}"'))
def _cited(world: World, facts: str) -> None:
    world.cited = numbers(facts)


@when("рахується покриття must-have")
def _must_have(world: World) -> None:
    world.must_have = must_have_coverage(
        world.requirements, world.entries, world.cited, world.live
    )


@then(
    parsers.parse(
        'пункт "{item}" має статус "{status}", факти "{facts}", причина "{reason}"'
    )
)
def _item(world: World, item: str, status: str, facts: str, reason: str) -> None:
    assert world.must_have is not None
    (found,) = [entry for entry in world.must_have.items if entry.item == item]
    assert (found.status.value, shown(found.fact_ids), found.reason or "-") == (
        status,
        facts,
        reason,
    )


@then(parsers.parse('серед невідомих пунктів: "{unknown}"'))
def _unknown(world: World, unknown: str) -> None:
    assert world.must_have is not None
    assert shown(world.must_have.unknown) == unknown


@then("покриття порожнє")
def _empty(world: World) -> None:
    assert world.must_have is not None
    assert (world.must_have.items, world.must_have.unknown) == ((), ())
