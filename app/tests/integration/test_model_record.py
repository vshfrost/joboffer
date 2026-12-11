"""Модель і версія промптів у записах: аналіз, CV і лист зберігають їх, старі записи лишаються порожніми."""

from datetime import datetime
from uuid import UUID

from anyio.from_thread import BlockingPortal

from domain.analysis.analysis import JobAnalysis
from domain.analysis.ids import AnalysisId
from domain.documents.document import CoverLetter, Cv, Document
from domain.documents.ids import DocumentId
from domain.jobs.ids import JobId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.documents_support import CV, LETTER
from tests.integration.jobs_support import ALICE, NOW, posting, uow

__all__ = ["uow"]

JOB = JobId(UUID(int=0xE001))
ANALYSIS = JobAnalysis.parse(score=70, summary="A backend role.")


async def add_job(uow: UnitOfWorkFactory) -> None:
    async with uow() as tx:
        await tx.jobs.add(ALICE, JOB, posting("job"), NOW)
        await tx.commit()


async def save_analysis(
    uow: UnitOfWorkFactory,
    model: str | None,
    prompt_version: str | None,
    now: datetime = NOW,
) -> None:
    async with uow() as tx:
        await tx.analyses.save(
            ALICE,
            AnalysisId(UUID(int=0xE002)),
            JOB,
            ANALYSIS,
            (),
            now,
            model=model,
            prompt_version=prompt_version,
        )
        await tx.commit()


async def read_analysis(uow: UnitOfWorkFactory) -> tuple[str | None, str | None]:
    async with uow() as tx:
        found = await tx.analyses.get(ALICE, JOB)
    assert found is not None
    return found.model, found.prompt_version


async def save_document(
    uow: UnitOfWorkFactory,
    content: Cv | CoverLetter,
    number: int,
    model: str | None,
    prompt_version: str | None,
) -> Document:
    async with uow() as tx:
        saved = await tx.documents.add(
            ALICE,
            DocumentId(UUID(int=0xE100 + number)),
            JOB,
            content,
            NOW,
            model=model,
            prompt_version=prompt_version,
        )
        await tx.commit()
    return saved


async def read_document(uow: UnitOfWorkFactory, number: int) -> Document:
    async with uow() as tx:
        found = await tx.documents.get(ALICE, number)
    assert found is not None
    return found


def test_an_analysis_saved_with_a_model_keeps_it_and_the_prompt_version(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    portal.call(save_analysis, uow, "claude-opus-5-5", "3f2a9c1b7d04")
    assert portal.call(read_analysis, uow) == ("claude-opus-5-5", "3f2a9c1b7d04")


def test_an_analysis_saved_without_a_model_has_no_model(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    portal.call(save_analysis, uow, None, None)
    assert portal.call(read_analysis, uow) == (None, None)


def test_a_repeated_analysis_replaces_the_model_and_the_version(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    portal.call(save_analysis, uow, "claude-opus-5-5", "aaaaaaaaaaaa")
    portal.call(save_analysis, uow, "claude-sonnet-5-5", "bbbbbbbbbbbb")
    assert portal.call(read_analysis, uow) == ("claude-sonnet-5-5", "bbbbbbbbbbbb")


def test_a_cv_saved_with_a_model_keeps_it_and_the_prompt_version(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    saved = portal.call(save_document, uow, CV, 1, "claude-opus-5-5", "c0ffee000001")
    assert (saved.model, saved.prompt_version) == ("claude-opus-5-5", "c0ffee000001")
    read = portal.call(read_document, uow, saved.number)
    assert (read.model, read.prompt_version) == ("claude-opus-5-5", "c0ffee000001")


def test_a_letter_saved_with_a_model_keeps_it_and_the_prompt_version(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    saved = portal.call(
        save_document, uow, LETTER, 1, "claude-sonnet-5-5", "c0ffee000002"
    )
    read = portal.call(read_document, uow, saved.number)
    assert (read.model, read.prompt_version) == ("claude-sonnet-5-5", "c0ffee000002")


def test_a_document_saved_without_a_model_has_no_model(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    portal.call(add_job, uow)
    saved = portal.call(save_document, uow, CV, 1, None, None)
    read = portal.call(read_document, uow, saved.number)
    assert (read.model, read.prompt_version) == (None, None)


def test_listing_a_jobs_documents_carries_the_model_of_each(
    portal: BlockingPortal, uow: UnitOfWorkFactory
) -> None:
    async def listed() -> list[tuple[str | None, str | None]]:
        async with uow() as tx:
            found = await tx.documents.list_for_job(ALICE, JOB)
        return [(item.model, item.prompt_version) for item in found]

    portal.call(add_job, uow)
    portal.call(save_document, uow, CV, 1, "claude-opus-5-5", "c0ffee000001")
    portal.call(save_document, uow, LETTER, 2, None, None)
    assert sorted(portal.call(listed), key=str) == [
        ("claude-opus-5-5", "c0ffee000001"),
        (None, None),
    ]
