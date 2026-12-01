"""Acceptance-набір: детермінований час та ID, зовнішні сервіси — фейки, база — справжній Postgres."""

from collections.abc import Iterator

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.core_conftest import (
    _core_denies_io,
    _warm_up_anyio,
    _warm_up_hypothesis,
    clock,
    ids,
    portal,
)

__all__ = [
    "_core_denies_io",
    "_warm_up_anyio",
    "_warm_up_hypothesis",
    "clock",
    "ids",
    "portal",
    "uow_factory",
]


@pytest.fixture
def uow_factory(
    portal: BlockingPortal, database: tuple[str, str]
) -> Iterator[UnitOfWorkFactory]:
    """UnitOfWorkFactory на Postgres воркера; перед сценарієм усі таблиці порожні (один `TRUNCATE … CASCADE`)."""
    url, tables = database
    engine = create_engine(url)

    async def truncate() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {tables} CASCADE"))

    portal.call(truncate)
    yield unit_of_work_factory(engine)
    portal.call(engine.dispose)
