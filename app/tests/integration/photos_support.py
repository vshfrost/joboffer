"""Помічник для інтеграційних тестів фото: версія CV з фото, покладена в базу сирою вставкою."""

import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from domain.documents.ids import DocumentId
from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.jobs_support import NOW, posting

_ids = iter(range(1, 10_000))


def _id() -> UUID:
    return UUID(int=0xE000 + next(_ids))


async def _cv_with_photo(
    uow: UnitOfWorkFactory,
    engine: AsyncEngine,
    user: UserId,
    photo_number: int | None,
    created_at: datetime,
    document_number: int,
) -> None:
    """Версія CV (сира вставка) з фото в шапці: так `last_used_at` з'являється в документах."""
    job_id = JobId(_id())
    async with uow() as tx:
        await tx.jobs.add(user, job_id, posting(f"job {document_number}"), NOW)
        await tx.commit()
    async with engine.begin() as conn:
        photo_id = None
        if photo_number is not None:
            photo_id = (
                await conn.execute(
                    text(
                        "SELECT id FROM photos "
                        "WHERE user_id = :user AND photo_number = :number"
                    ),
                    {"user": user.value, "number": photo_number},
                )
            ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO documents (id, user_id, document_number, job_id, kind, "
                "version, content, created_at, photo_id) VALUES (:id, :user, :number, "
                ":job, 'cv', 1, CAST(:content AS jsonb), :created, :photo)"
            ),
            {
                "id": DocumentId(_id()).value,
                "user": user.value,
                "number": document_number,
                "job": job_id.value,
                "content": json.dumps({}),
                "created": created_at,
                "photo": photo_id,
            },
        )
