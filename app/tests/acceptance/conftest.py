"""Acceptance-набір: детермінований час та ID, зовнішні сервіси — фейки, база — справжній Postgres."""

from tests.support.core_conftest import (
    _core_denies_io,
    _warm_up_anyio,
    _warm_up_hypothesis,
    clock,
    ids,
    portal,
)
from tests.support.uow_fixtures import db, uow_factory

__all__ = [
    "_core_denies_io",
    "_warm_up_anyio",
    "_warm_up_hypothesis",
    "clock",
    "db",
    "ids",
    "portal",
    "uow_factory",
]
