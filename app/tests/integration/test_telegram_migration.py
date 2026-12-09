"""Міграція прив'язки Telegram на чистій базі: вперед, назад, знову вперед; один чат — один користувач."""

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import downgrade, upgrade

BEFORE = "0039"
INSERT_USER = (
    "INSERT INTO users (id, email, display_name, version, created_at) "
    "VALUES (gen_random_uuid(), :email, 'A', 1, now()) RETURNING id"
)
INSERT_CHANNEL = (
    "INSERT INTO followup_channels (user_id, telegram_chat_id) VALUES (:u, :chat)"
)


async def schema(url: str) -> tuple[set[str], set[str]]:
    """Таблиці бази і колонки `followup_channels`."""
    engine = create_engine(url)
    try:
        async with engine.connect() as conn:
            tables = await conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
            columns = await conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'followup_channels'"
                )
            )
            return set(tables.scalars()), set(columns.scalars())
    finally:
        await engine.dispose()


async def migrate(url: str) -> None:
    engine = create_engine(url)
    try:
        await upgrade(engine)
    finally:
        await engine.dispose()


async def back(url: str) -> None:
    engine = create_engine(url)
    try:
        await downgrade(engine, BEFORE)
    finally:
        await engine.dispose()


def test_link_codes_and_the_username_come_and_go_with_the_migration(
    portal: BlockingPortal, scratch_url: str
) -> None:
    portal.call(migrate, scratch_url)
    tables, columns = portal.call(schema, scratch_url)
    assert "telegram_link_codes" in tables
    assert "telegram_username" in columns

    portal.call(back, scratch_url)
    tables, columns = portal.call(schema, scratch_url)
    assert "telegram_link_codes" not in tables
    assert "telegram_username" not in columns
    assert {"followup_channels", "followup_states", "users"} <= tables

    portal.call(migrate, scratch_url)
    tables, columns = portal.call(schema, scratch_url)
    assert "telegram_link_codes" in tables
    assert "telegram_username" in columns


def test_the_database_refuses_one_chat_for_two_users_but_allows_many_empty_channels(
    portal: BlockingPortal, scratch_url: str
) -> None:
    async def run() -> None:
        engine = create_engine(scratch_url)
        try:
            await upgrade(engine)
            async with engine.begin() as conn:
                users = [
                    (
                        await conn.execute(text(INSERT_USER), {"email": email})
                    ).scalar_one()
                    for email in ("a@example.com", "b@example.com", "c@example.com")
                ]
                await conn.execute(text(INSERT_CHANNEL), {"u": users[0], "chat": 111})
                await conn.execute(text(INSERT_CHANNEL), {"u": users[1], "chat": None})
                await conn.execute(text(INSERT_CHANNEL), {"u": users[2], "chat": None})
            async with engine.begin() as conn:
                other = (
                    await conn.execute(text(INSERT_USER), {"email": "d@example.com"})
                ).scalar_one()
                with pytest.raises(IntegrityError):
                    await conn.execute(text(INSERT_CHANNEL), {"u": other, "chat": 111})
        finally:
            await engine.dispose()

    portal.call(run)
