"""Кроки для features/import_v1.feature: use case імпорту з in-memory портами."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.contracts.v1_import import ImportReport, ImportV1
from application.ports.v1_import import (
    Copied,
    ImportedDocument,
    V1PdfArchive,
    V1Transfer,
)
from application.v1_import.use_cases import ImportV1UseCases
from domain.documents.ids import DocumentId

scenarios("features/import_v1.feature")


class FakeTransfer:
    def __init__(self, world: World) -> None:
        self._world = world

    async def copy(self) -> Copied:
        return Copied(
            counts=(("documents", 2),),
            documents=(
                ImportedDocument(3, DocumentId(UUID(int=3))),
                ImportedDocument(5, DocumentId(UUID(int=5))),
            ),
        )

    async def commit(self) -> None:
        if self._world.commit_fails:
            raise RuntimeError("commit failed")
        self._world.committed = True


class FakeSource:
    def __init__(self, world: World) -> None:
        self._world = world

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[V1Transfer]:
        try:
            yield FakeTransfer(self._world)
        finally:
            self._world.closed = True


class FakeArchive:
    def __init__(self, present: set[int]) -> None:
        self._present = present

    async def read(self, v1_id: int) -> bytes | None:
        return b"%PDF" if v1_id in self._present else None


class FakeSink:
    def __init__(self) -> None:
        self.files: dict[DocumentId, bytes] = {}

    async def write(self, document_id: DocumentId, data: bytes) -> None:
        self.files[document_id] = data

    async def delete(self, document_id: DocumentId) -> None:
        self.files.pop(document_id, None)


class World:
    def __init__(self) -> None:
        self.archive: V1PdfArchive | None = None
        self.sink = FakeSink()
        self.commit_fails = False
        self.committed = False
        self.closed = False
        self.report: ImportReport | None = None
        self.error: Exception | None = None


@pytest.fixture
def world() -> World:
    return World()


@given("тека PDF v1 не задана")
def no_archive(world: World) -> None:
    world.archive = None


@given(parsers.parse("у теці PDF v1 є лише документ {number:d}"))
def only_document(world: World, number: int) -> None:
    world.archive = FakeArchive({number})


@given(parsers.parse("у теці PDF v1 є документи {first:d} і {second:d}"))
def both_documents(world: World, first: int, second: int) -> None:
    world.archive = FakeArchive({first, second})


@given("фіксація транзакції падає")
def commit_fails(world: World) -> None:
    world.commit_fails = True


def run(world: World, portal: BlockingPortal, apply: bool) -> None:
    use_cases = ImportV1UseCases(FakeSource(world), world.archive, world.sink)
    try:
        world.report = portal.call(use_cases.run, ImportV1(apply=apply))
    except RuntimeError as error:
        world.error = error


@when("я запускаю імпорт у пробному режимі")
def dry_run(world: World, portal: BlockingPortal) -> None:
    run(world, portal, apply=False)


@when("я запускаю імпорт із застосуванням")
def apply_run(world: World, portal: BlockingPortal) -> None:
    run(world, portal, apply=True)


@then(
    parsers.parse(
        'звіт: застосовано "{applied}", PDF скопійовано {copied:d}, '
        'бракує документів "{missing}"'
    )
)
def report_is(world: World, applied: str, copied: int, missing: str) -> None:
    assert world.report is not None
    assert world.report.applied is (applied == "так")
    assert world.report.pdfs_copied == copied
    assert world.report.missing_pdfs == tuple(int(n) for n in missing.split(", "))
    assert world.report.counts == (("documents", 2),)


@then("транзакцію відкочено")
def rolled_back(world: World) -> None:
    assert world.closed
    assert not world.committed


@then("транзакцію зафіксовано")
def committed(world: World) -> None:
    assert world.committed


@then("PDF у теці v2 немає")
def no_files(world: World) -> None:
    assert world.sink.files == {}


@then(parsers.parse("у теці v2 лежить {count:d} PDF"))
def files_count(world: World, count: int) -> None:
    assert len(world.sink.files) == count


@then("імпорт завершується помилкою")
def failed(world: World) -> None:
    assert world.error is not None
