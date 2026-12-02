"""Помічники для інтеграційних тестів, що кладуть подачі напряму в репозиторій."""

from datetime import date, datetime, timedelta

from domain.applications.application import (
    Application,
    ApplicationChannel,
    ApplicationStatus,
    NewApplication,
)
from domain.identity.ids import UserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.jobs_support import NOW

LATER = NOW + timedelta(days=3)


def details(**fields: object) -> NewApplication:
    base: dict[str, object] = {
        "applied_on": date(2026, 1, 1),
        "channel": ApplicationChannel.EMAIL,
    }
    return NewApplication(**(base | fields))  # type: ignore[arg-type]


async def _save(
    uow: UnitOfWorkFactory,
    user_id: UserId,
    number: int,
    new: NewApplication,
    now: datetime = NOW,
) -> Application:
    async with uow() as tx:
        saved = await tx.applications.save(user_id, number, new, now)
        await tx.commit()
        return saved


async def _move(
    uow: UnitOfWorkFactory,
    user_id: UserId,
    number: int,
    status: ApplicationStatus,
    now: datetime = LATER,
) -> Application:
    async with uow() as tx:
        moved = await tx.applications.set_status(user_id, number, status, now)
        await tx.commit()
        return moved
