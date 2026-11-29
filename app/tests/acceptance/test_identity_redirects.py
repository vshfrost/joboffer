"""Кроки для features/identity_redirects.feature: правило безпечного шляху після входу (чиста функція)."""

import pytest
from pytest_bdd import parsers, scenarios, then, when

from domain.identity.redirects import safe_next_path

scenarios("features/identity_redirects.feature")

MARKS = {"[TAB]": "\t", "[NL]": "\n", "[BS]": "\\"}
EMPTY = "порожній"


class Outcome:
    path: str | None = None


@pytest.fixture
def outcome() -> Outcome:
    return Outcome()


def decode(text: str) -> str:
    for mark, char in MARKS.items():
        text = text.replace(mark, char)
    return text


@when(parsers.parse('після входу просять повернути на "{raw}"'))
def _ask(outcome: Outcome, raw: str) -> None:
    outcome.path = safe_next_path("" if raw == EMPTY else decode(raw))


@when("після входу шляху нема")
def _ask_nothing(outcome: Outcome) -> None:
    outcome.path = safe_next_path(None)


@then(parsers.parse('користувач іде на "{path}"'))
def _goes(outcome: Outcome, path: str) -> None:
    assert outcome.path == decode(path)
