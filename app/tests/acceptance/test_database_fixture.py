"""Фікстура `uow_factory`: порожня база на сценарій, IO відкрито лише для Postgres."""

import socket
from datetime import UTC, datetime
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal

from domain.identity.email import Email
from domain.identity.ids import UserId
from domain.identity.password import PasswordHash
from domain.identity.user import DisplayName, User
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.isolation import CoreIsolationError

EMAIL = Email("taras@example.com")


def _user() -> User:
    return User.register(
        id=UserId(UUID(int=1)),
        email=EMAIL,
        display_name=DisplayName("Богдан"),
        password_hash=PasswordHash("$test$1"),
        now=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
    )


def _add_and_find(
    portal: BlockingPortal, uow_factory: UnitOfWorkFactory
) -> User | None:
    async def run() -> User | None:
        async with uow_factory() as uow:
            before = await uow.users.find_by_email(EMAIL)
            await uow.users.add(_user())
            await uow.commit()
            return before

    return portal.call(run)


def test_first_scenario_sees_an_empty_database(
    portal: BlockingPortal, uow_factory: UnitOfWorkFactory
) -> None:
    assert _add_and_find(portal, uow_factory) is None


def test_the_next_scenario_sees_an_empty_database_again(
    portal: BlockingPortal, uow_factory: UnitOfWorkFactory
) -> None:
    assert _add_and_find(portal, uow_factory) is None


def test_the_network_stays_closed_except_for_the_database(
    uow_factory: UnitOfWorkFactory,
) -> None:
    with (
        pytest.raises(CoreIsolationError),
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
    ):
        sock.connect(("192.0.2.1", 80))
    with pytest.raises(CoreIsolationError):
        socket.getaddrinfo("example.com", 80)
