"""Міграція follow-up на чистій базі: вперед, назад, знову вперед; сусідні таблиці не зачеплені."""

from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import downgrade, upgrade

BEFORE = "0038"
TABLES = {"followup_channels", "followup_states", "followup_actions"}


async def tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
            return set(rows.scalars())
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


def test_followup_tables_come_and_go_with_the_migration(
    portal: BlockingPortal, scratch_url: str
) -> None:
    portal.call(migrate, scratch_url)
    assert portal.call(tables, scratch_url) >= TABLES

    portal.call(back, scratch_url)
    left = portal.call(tables, scratch_url)
    assert not TABLES & left
    assert {"users", "applications", "jobs"} <= left

    portal.call(migrate, scratch_url)
    assert portal.call(tables, scratch_url) >= TABLES


def test_deleting_a_user_removes_their_followup_data(
    portal: BlockingPortal, scratch_url: str
) -> None:
    async def run() -> int:
        engine = create_engine(scratch_url)
        try:
            await upgrade(engine)
            async with engine.begin() as conn:
                row = await conn.execute(
                    text(
                        "INSERT INTO users (id, email, display_name, version, created_at) "
                        "VALUES (gen_random_uuid(), 'a@example.com', 'A', 1, now()) RETURNING id"
                    )
                )
                user = row.scalar_one()
                await conn.execute(
                    text(
                        "INSERT INTO followup_channels (user_id, telegram_chat_id) "
                        "VALUES (:u, 111)"
                    ),
                    {"u": user},
                )
                await conn.execute(text("DELETE FROM users"))
                left = await conn.execute(
                    text("SELECT count(*) FROM followup_channels")
                )
                return int(left.scalar_one())
        finally:
            await engine.dispose()

    assert portal.call(run) == 0
