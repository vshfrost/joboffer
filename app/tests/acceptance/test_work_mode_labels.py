"""Кроки для features/work_mode_labels.feature."""

import pytest
from pytest_bdd import parsers, scenarios, then, when

from domain.profile.modes import WorkMode
from domain.sources.labels import parse_work_mode_label

scenarios("features/work_mode_labels.feature")


@pytest.fixture
def parsed() -> list[WorkMode | None]:
    return []


@when(parsers.parse('ATS віддає позначку формату "{label}"'))
def parse(parsed: list[WorkMode | None], label: str) -> None:
    raw = None if label == "(нема)" else label.replace("[SP]", " ")
    parsed.append(parse_work_mode_label(raw))


@then(parsers.parse('формат роботи — "{expected}"'))
def mode_is(parsed: list[WorkMode | None], expected: str) -> None:
    assert parsed == [None if expected == "-" else WorkMode(expected)]
