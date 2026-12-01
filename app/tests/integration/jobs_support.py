"""Спільні дані й fixtures integration-тестів репозиторіїв: користувачі ALICE і BOB, вакансії, `uow`."""

from datetime import UTC, datetime
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from domain.identity.email import Email
from domain.identity.ids import UserId
from domain.identity.password import PasswordHash
from domain.identity.user import DisplayName, User
from domain.jobs.ids import JobId
from domain.jobs.job import NewJob
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory

NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
ALICE = UserId(UUID(int=1))
BOB = UserId(UUID(int=2))


def posting(body: str = "Senior Python engineer", **fields: str | None) -> NewJob:
    base: dict[str, str | None] = {
        "url": None,
        "title": None,
        "company": None,
        "linkedin_id": None,
        "location": None,
    }
    return NewJob(text=body, **(base | fields))  # type: ignore[arg-type]


@pytest.fixture
def uow(portal: BlockingPortal, engine: AsyncEngine) -> UnitOfWorkFactory:
    async def prepare() -> None:
        async with engine.begin() as conn:
            await conn.execute(text("TRUNCATE users CASCADE"))
        factory = unit_of_work_factory(engine)
        async with factory() as tx:
            for number, user_id in enumerate((ALICE, BOB), start=1):
                await tx.users.add(
                    User.register(
                        id=user_id,
                        email=Email(f"user{number}@example.com"),
                        display_name=DisplayName(f"User {number}"),
                        password_hash=PasswordHash("$test$"),
                        now=NOW,
                    )
                )
            await tx.commit()

    portal.call(prepare)
    return unit_of_work_factory(engine)


async def _add(
    uow: UnitOfWorkFactory,
    user_id: UserId,
    job: NewJob,
    now: datetime = NOW,
    number: int | None = None,
) -> int:
    async with uow() as tx:
        added = await tx.jobs.add(
            user_id, JobId(UUID(int=0xA000 + _seq())), job, now, number
        )
        await tx.commit()
        return added


_counter = iter(range(1, 10_000))


def _seq() -> int:
    return next(_counter)
