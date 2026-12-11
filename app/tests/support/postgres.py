"""Справжній Postgres для тестів: один контейнер на воркер xdist, схема через `upgrade` один раз."""

import os
from collections.abc import Iterator
from typing import Any

import anyio
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from testcontainers.community.postgres import PostgresContainer

from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import upgrade
from tests.support.isolation import io_allowed
from tests.support.postgres_port import postgres_host_binding

POSTGRES_IMAGE = (
    "pgvector/pgvector:0.8.7-pg18-trixie"  # той самий тег, що в infra/compose.yaml
)
MIGRATIONS_TABLE = "alembic_version"
FAST_SETTINGS = (
    "postgres -c fsync=off -c synchronous_commit=off -c full_page_writes=off"
)


async def _prepare(url: str) -> str:
    """Мігрує схему до head і повертає список усіх таблиць для `TRUNCATE`."""
    engine = create_engine(url)
    try:
        await upgrade(engine)
        async with engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT quote_ident(tablename) FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename <> :migrations "
                    "ORDER BY tablename"
                ),
                {"migrations": MIGRATIONS_TABLE},
            )
            return ", ".join(rows.scalars())
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def database() -> Iterator[tuple[str, str]]:
    """(URL бази, усі її таблиці). Порт фіксований, лише на 127.0.0.1."""
    host_binding = postgres_host_binding(os.environ.get("PYTEST_XDIST_WORKER"))
    with io_allowed():  # Docker-клієнт читає файли й сокет, міграції — файли
        pg = PostgresContainer(POSTGRES_IMAGE, driver="psycopg")
        # Тестова база одноразова: дані в пам'яті й без fsync — сценарії фіксують транзакції тисячі разів.
        pg.with_tmpfs_mount("/var/lib/postgresql")
        pg.with_command(FAST_SETTINGS)
        # with_bind_ports приймає лише порт, а docker-py — і (адреса, порт): так порт не відкривається на 0.0.0.0.
        ports: dict[str, Any] = pg.ports
        ports["5432/tcp"] = host_binding
        pg.start()
        url = pg.get_connection_url()
        tables = anyio.run(_prepare, url)
    try:
        yield url, tables
    finally:
        with io_allowed():
            pg.stop()


@pytest.fixture(scope="session")
def database_url(database: tuple[str, str]) -> str:
    return database[0]


def database_address(url: str) -> tuple[str, int]:
    """Хост і порт бази: єдине місце, куди core-тест із базою має право підключатися."""
    parsed = make_url(url)
    assert parsed.host is not None
    assert parsed.port is not None
    return parsed.host, parsed.port
