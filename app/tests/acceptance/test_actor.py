"""Кроки для features/actor.feature: інваріанти Actor."""

from uuid import UUID

import pytest
from pytest_bdd import parsers, scenarios, then, when

from application.contracts.actor import Actor, Channel, Scope
from domain.identity.ids import GrantId, UserId
from domain.shared.errors import InvalidValue

scenarios("features/actor.feature")

USER = UserId(UUID(int=1))
GRANT = GrantId(UUID(int=2))


class Built:
    def __init__(self) -> None:
        self.actor: Actor | None = None
        self.error: InvalidValue | None = None


def build(
    built: Built,
    channel: str,
    *,
    grant: bool = False,
    scopes: frozenset[Scope] = frozenset({Scope.READ, Scope.WRITE}),
    client_id: str = "web",
    correlation_id: str = "req-1",
) -> None:
    try:
        built.actor = Actor(
            user_id=USER,
            channel=Channel(channel),
            client_id=client_id,
            grant_id=GRANT if grant else None,
            scopes=scopes,
            correlation_id=correlation_id,
        )
    except InvalidValue as error:
        built.error = error


@pytest.fixture
def built() -> Built:
    return Built()


@when(
    parsers.parse(
        'я створюю актора каналу "{channel}" з полем "{field}" зі значенням "{value}"'
    )
)
def blank_field(built: Built, channel: str, field: str, value: str) -> None:
    text = "" if value == "(порожньо)" else value.replace("[SP]", " ")
    if field == "client_id":
        build(built, channel, client_id=text)
    else:
        build(built, channel, correlation_id=text)


@when(parsers.parse('я створюю актора каналу "{channel}" без прав'))
def no_scopes(built: Built, channel: str) -> None:
    build(built, channel, scopes=frozenset())


@when(parsers.parse('я створюю актора каналу "{channel}" без grant'))
def no_grant(built: Built, channel: str) -> None:
    build(built, channel)


@when(parsers.parse('я створюю актора каналу "{channel}" з grant'))
def with_grant(built: Built, channel: str) -> None:
    build(built, channel, grant=True)


@when(parsers.parse('я створюю актора каналу "{channel}" лише з правом читання'))
def read_only(built: Built, channel: str) -> None:
    build(built, channel, scopes=frozenset({Scope.READ}))


@then(parsers.parse('актор відхилено через поле "{field}"'))
def rejected(built: Built, field: str) -> None:
    assert built.error is not None
    assert built.error.field == field


@then("актор створено")
def created(built: Built) -> None:
    assert built.error is None
    assert built.actor is not None
