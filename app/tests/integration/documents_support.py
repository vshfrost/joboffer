"""Помічники для інтеграційних тестів, що кладуть документи напряму в репозиторій."""

from datetime import datetime
from uuid import UUID

from domain.documents.document import (
    Claim,
    CoverLetter,
    Cv,
    CvEntry,
    CvSection,
    CvSectionName,
    Document,
)
from domain.documents.ids import DocumentId
from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.jobs_support import NOW, posting

_ids = iter(range(1, 10_000))


def _id() -> UUID:
    return UUID(int=0xD000 + next(_ids))


CV = Cv(
    headline=Claim("Senior Backend Engineer", (1,)),
    summary=Claim("Payments backend", (2, 3)),
    sections=(
        CvSection(
            CvSectionName.EXPERIENCE,
            (
                CvEntry(
                    Claim("Engineer · Acme", (4,)),
                    (Claim("Built APIs", (5,)), Claim("Cut latency", (6,))),
                    meta=Claim("2021 - 2024", (7,)),
                    subtitle=Claim("Payments team of 5", (8,)),
                ),
            ),
        ),
        CvSection(CvSectionName.SKILLS, (CvEntry(Claim("Backend", (9,))),)),
    ),
)
LETTER = CoverLetter(
    ("Dear team,", " ".join(["word"] * 150), "Best regards,\nAlex"), (1, 2)
)


async def _job(
    uow: UnitOfWorkFactory, user: UserId, body: str = "job"
) -> tuple[int, JobId]:
    job_id = JobId(_id())
    async with uow() as tx:
        number = await tx.jobs.add(user, job_id, posting(body), NOW)
        await tx.commit()
    return number, job_id


async def _save(
    uow: UnitOfWorkFactory,
    user: UserId,
    job: tuple[int, JobId],
    content: Cv | CoverLetter = CV,
    now: datetime = NOW,
    number: int | None = None,
) -> Document:
    async with uow() as tx:
        saved = await tx.documents.add(
            user, DocumentId(_id()), job[1], content, now, number
        )
        await tx.commit()
        return saved
