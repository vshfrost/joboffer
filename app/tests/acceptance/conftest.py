"""Acceptance-набір: детермінований час та ID, зовнішні сервіси — фейки, база — справжній Postgres."""

from collections.abc import Iterator

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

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
from tests.support.database import Database
from tests.support.isolation import database_allowed
from tests.support.postgres import database_address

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


# Таблиці без зв'язку з `users` через ON DELETE CASCADE, за адресою бази: їх чистить лише `TRUNCATE`.
_INDEPENDENT_TABLES: dict[str, str] = {}


async def _independent_tables(engine: AsyncEngine, tables: str) -> str:
    """Таблиці, яких не прибирає `DELETE FROM users`; усі інші каскадом ідуть за користувачем."""
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT conrelid::regclass::text, confrelid::regclass::text "
                "FROM pg_constraint WHERE contype = 'f' AND confdeltype = 'c' "
                "AND connamespace = 'public'::regnamespace"
            )
        )
        cascades = [(child, parent) for child, parent in rows]
    reached = {"users"}
    grown = True
    while grown:
        grown = False
        for child, parent in cascades:
            if parent in reached and child not in reached:
                reached.add(child)
                grown = True
    return ", ".join(name for name in tables.split(", ") if name not in reached)


@pytest.fixture
def uow_factory(
    portal: BlockingPortal, database: tuple[str, str]
) -> Iterator[UnitOfWorkFactory]:
    """UnitOfWorkFactory на Postgres воркера; перед сценарієм усі таблиці порожні.

    Повний `TRUNCATE` 50+ таблиць коштує ~35 мс на сценарій, тож користувачів (а з ними каскадом усе їхнє)
    прибирає `DELETE`, а `TRUNCATE … CASCADE` лишається лише для таблиць поза каскадом від `users`."""
    url, tables = database
    engine = create_engine(url)

    async def clear() -> None:
        if url not in _INDEPENDENT_TABLES:
            _INDEPENDENT_TABLES[url] = await _independent_tables(engine, tables)
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users"))
            if _INDEPENDENT_TABLES[url]:
                await conn.execute(text(f"TRUNCATE {_INDEPENDENT_TABLES[url]} CASCADE"))

    with database_allowed(database_address(url)):
        portal.call(clear)
        try:
            yield unit_of_work_factory(engine)
        finally:
            portal.call(engine.dispose)


@pytest.fixture
def db(portal: BlockingPortal, uow_factory: UnitOfWorkFactory) -> Database:
    return Database(portal, uow_factory)
