"""Міграція векторів фактів: старі факти читаються, таблиця є, вектор іде разом з фактом, відкат чистий."""

from uuid import UUID

from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import downgrade, upgrade

BEFORE = "0041"
USER = UUID(int=0xE001)
FACT = UUID(int=0xE002)


async def migrate_with_a_fact(url: str) -> tuple[int, list[str], list[str]]:
    engine = create_engine(url)
    try:
        await upgrade(engine, BEFORE)
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, display_name, version, created_at) "
                    "VALUES (:user, 'old@example.com', 'Old', 1, now())"
                ),
                {"user": USER},
            )
            await conn.execute(
                text(
                    "INSERT INTO facts (id, user_id, fact_number, kind, text, text_hash, "
                    "confirmed, created_at, updated_at) "
                    "VALUES (:fact, :user, 1, 'skill', 'Python', 'python', true, now(), now())"
                ),
                {"fact": FACT, "user": USER},
            )
        await upgrade(engine)
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO fact_embeddings (fact_id, model, text_digest, embedding, created_at) "
                    "VALUES (:fact, 'm', 'd', '[1,2,3]', now())"
                ),
                {"fact": FACT},
            )
            facts = (
                await conn.execute(text("SELECT count(*) FROM facts"))
            ).scalar_one()
            await conn.execute(text("DELETE FROM facts"))
            left = (
                await conn.execute(text("SELECT model FROM fact_embeddings"))
            ).scalars()
            after_delete = list(left)
        await downgrade(engine, BEFORE)
        async with engine.connect() as conn:
            tables = (
                await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_name = 'fact_embeddings'"
                    )
                )
            ).scalars()
            return facts, after_delete, list(tables)
    finally:
        await engine.dispose()


def test_fact_survives_the_migration_its_vector_goes_with_it_and_downgrade_drops_the_table(
    portal: BlockingPortal, scratch_url: str
) -> None:
    facts, vectors_after_delete, tables = portal.call(migrate_with_a_fact, scratch_url)

    assert facts == 1
    assert vectors_after_delete == []
    assert tables == []
