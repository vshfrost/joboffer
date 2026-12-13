"""Тестова база на образі з pgvector: розширення `vector` вмикається й працює."""

from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


def test_vector_extension_can_be_enabled(
    portal: BlockingPortal, scratch_url: str
) -> None:
    async def distance() -> object:
        target = create_async_engine(scratch_url)
        try:
            async with target.begin() as conn:
                await conn.execute(text("CREATE EXTENSION vector"))
                result = await conn.execute(
                    text("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector")
                )
                return result.scalar_one()
        finally:
            await target.dispose()

    assert portal.call(distance) == 1.0
