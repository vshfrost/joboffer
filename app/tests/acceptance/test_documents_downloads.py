"""Кроки для features/documents_downloads.feature: одноразові посилання на PDF (use case
`DocumentDownloads` + Postgres)."""

import asyncio
import hashlib
from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.contracts.actor import Actor, Channel, Scope
from application.contracts.documents import DownloadLinkData, PdfFileData
from application.documents.downloads import DocumentDownloads
from application.documents.use_cases import DocumentUseCases
from domain.documents.document import CoverLetter, Cv
from domain.documents.download import DOWNLOAD_TTL
from domain.documents.ids import DocumentId
from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from domain.jobs.job import NewJob
from domain.profile.contacts import Contacts
from domain.profile.profile import Profile
from domain.shared.errors import DomainError
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.acceptance.test_documents import FakePrompts
from tests.support.clock import FakeClock
from tests.support.database import Database
from tests.support.downloads import CV, LETTER, SequentialTokens
from tests.support.ids import SequentialIds
from tests.support.pdf import Shop
from tests.support.users import create_user

scenarios("features/documents_downloads.feature")


class Library:
    """Користувачі з документами в Postgres і PDF у фейковому сховищі файлів, і use case посилань над ними."""

    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
    ) -> None:
        self.portal = portal
        self.clock = clock
        self.ids = ids
        self.uow_factory = uow_factory
        self.shop = Shop()
        self.downloads = DocumentDownloads(
            uow_factory, clock, SequentialTokens(), self.shop.output().files
        )
        self.documents = DocumentUseCases(
            uow_factory, clock, ids, FakePrompts(), self.shop.output()
        )
        self.last_job: dict[UserId, JobId] = {}

    def user(self, full_name: str) -> Actor:
        user_id = UserId(self.ids.new())
        create_user(self.portal, self.uow_factory, user_id, full_name, self.clock.now())

        async def profile() -> None:
            async with self.uow_factory() as uow:
                await uow.profiles.replace(
                    user_id,
                    Profile(contacts=Contacts(full_name=full_name)),
                    self.clock.now(),
                )
                await uow.commit()

        self.portal.call(profile)
        return Actor(
            user_id=user_id,
            channel=Channel.WEB,
            client_id="web",
            grant_id=None,
            scopes=frozenset(Scope),
            correlation_id="test",
        )

    async def save(
        self,
        actor: Actor,
        content: Cv | CoverLetter = CV,
        pdf: bytes | None = b"%PDF",
        same_job: bool = False,
    ) -> int:
        """Кладе документ користувача (і його PDF, якщо `pdf` не None) напряму в базу й сховище файлів;
        `same_job` — у ту саму вакансію, що й попередній."""
        async with self.uow_factory() as uow:
            job_id = self.last_job[actor.user_id] if same_job else JobId(self.ids.new())
            if not same_job:
                await uow.jobs.add(
                    actor.user_id,
                    job_id,
                    NewJob(text=f"Backend engineer {job_id.value}"),
                    self.clock.now(),
                )
                self.last_job[actor.user_id] = job_id
            document = await uow.documents.add(
                actor.user_id,
                DocumentId(self.ids.new()),
                job_id,
                content,
                self.clock.now(),
            )
            await uow.commit()
        if pdf is not None:
            await self.shop.output().files.write(document.id, pdf)
        return document.number

    async def document_id(self, actor: Actor, number: int) -> DocumentId:
        async with self.uow_factory() as uow:
            document = await uow.documents.get(actor.user_id, number)
        assert document is not None
        return document.id


class World:
    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
        db: Database,
    ) -> None:
        self.portal = portal
        self.db = db
        self.library = Library(portal, clock, ids, uow_factory)
        self.race: list[object] = []
        self.actors: dict[str, Actor] = {}
        self.current = ""
        self.link: DownloadLinkData | None = None
        self.requested_at = clock.now()
        self.file: PdfFileData | None = None
        self.error: DomainError | None = None

    @property
    def actor(self) -> Actor:
        return self.actors[self.current]

    def become(self, name: str) -> None:
        if name not in self.actors:
            self.actors[name] = self.library.user(name)
        self.current = name

    def forget_outcome(self) -> None:
        self.file = None
        self.error = None


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
    db: Database,
) -> World:
    return World(portal, clock, ids, uow_factory, db)


@given(parsers.parse('є користувач "{name}"'))
def _user(world: World, name: str) -> None:
    world.become(name)


@given("у нього є CV з PDF")
def _cv(world: World) -> None:
    world.portal.call(world.library.save, world.actor, CV)


@given("у нього є CV без PDF")
def _cv_without_pdf(world: World) -> None:
    world.portal.call(world.library.save, world.actor, CV, None)


@given("у нього є ще одне CV до тієї ж вакансії з PDF")
def _newer_cv(world: World) -> None:
    world.portal.call(world.library.save, world.actor, CV, b"%PDF", True)


@given("у нього є лист з PDF")
def _letter(world: World) -> None:
    world.portal.call(world.library.save, world.actor, LETTER)


@given(parsers.parse("минає {minutes:d} хв"))
def _time_passes(world: World, minutes: int) -> None:
    world.library.clock.advance(timedelta(minutes=minutes))


def request_link(world: World, actor: Actor, number: int) -> None:
    world.forget_outcome()
    world.requested_at = world.library.clock.now()
    try:
        world.link = world.portal.call(
            world.library.downloads.create_link, actor, number
        )
    except DomainError as error:
        world.error = error


@given(parsers.parse("він просить посилання на документ {number:d}"))
@when(parsers.parse("він просить посилання на документ {number:d}"))
def _request(world: World, number: int) -> None:
    request_link(world, world.actor, number)


@when(parsers.parse('"{name}" просить посилання на документ {number:d}'))
def _request_as(world: World, name: str, number: int) -> None:
    world.become(name)
    request_link(world, world.actor, number)


@given("посилання використовують")
@when("посилання використовують")
def _redeem(world: World) -> None:
    assert world.link is not None, "посилання не видавали"
    redeem(world, world.link.token)


@given("замінені документи прибирають")
@when("замінені документи прибирають")
def _prune(world: World) -> None:
    world.portal.call(world.library.documents.prune_superseded, True)


@when("посилання одночасно використовують двічі")
def _redeem_twice(world: World) -> None:
    assert world.link is not None, "посилання не видавали"
    downloads = world.library.downloads
    token = world.link.token

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                downloads.redeem(token), downloads.redeem(token), return_exceptions=True
            )
        )

    world.forget_outcome()
    world.race = world.portal.call(race)


@when(parsers.parse('використовують токен "{token}"'))
def _redeem_token(world: World, token: str) -> None:
    redeem(world, token)


def redeem(world: World, token: str) -> None:
    world.forget_outcome()
    try:
        world.file = world.portal.call(world.library.downloads.redeem, token)
    except DomainError as error:
        world.error = error


@when(parsers.parse("PDF документа {number:d} з'являється"))
def _pdf_appears(world: World, number: int) -> None:
    document_id = world.portal.call(world.library.document_id, world.actor, number)
    world.portal.call(world.library.shop.output().files.write, document_id, b"%PDF")


@given(parsers.parse('відповідь: "{message}"'))
@then(parsers.parse('відповідь: "{message}"'))
def _answer(world: World, message: str) -> None:
    assert world.error is not None, "помилки не було"
    assert str(world.error) == message


@then(parsers.parse('посилання має токен "{token}", назву файлу "{name}" і діє 10 хв'))
def _link(world: World, token: str, name: str) -> None:
    assert world.error is None, world.error
    assert world.link is not None
    assert (world.link.token, world.link.file_name) == (token, name)
    assert world.link.expires_at == world.requested_at + DOWNLOAD_TTL
    assert timedelta(minutes=10) == DOWNLOAD_TTL


@then(parsers.parse('віддано файл "{name}" з вмістом "{content}"'))
def _file(world: World, name: str, content: str) -> None:
    assert world.error is None, world.error
    assert world.file is not None
    assert (world.file.file_name, world.file.data) == (name, content.encode())


@then('одне використання віддало файл, а друге — "Посилання недійсне."')
def _only_one_wins(world: World) -> None:
    files = [item for item in world.race if isinstance(item, PdfFileData)]
    failures = [item for item in world.race if isinstance(item, DomainError)]
    assert (len(files), len(failures)) == (1, 1), world.race
    assert str(failures[0]) == "Посилання недійсне."


@then("у базі лише дайджест токена посилання, самого токена нема")
def _digest_only(world: World) -> None:
    assert world.link is not None
    ((digest, owner, expires, used),) = world.db.rows(
        "SELECT token_digest, user_id, expires_at, used_at FROM document_download_links"
    )
    assert digest == hashlib.sha256(world.link.token.encode()).hexdigest()
    assert owner == world.actor.user_id.value
    assert expires == world.requested_at + DOWNLOAD_TTL
    assert used is None
    assert world.link.token not in " ".join(
        str(value)
        for value in world.db.rows("SELECT * FROM document_download_links")[0]
    )


@then(
    parsers.parse("посилання позначено використаним через {minutes:d} хв після видачі")
)
def _used_at(world: World, minutes: int) -> None:
    used = world.db.scalar("SELECT used_at FROM document_download_links")
    assert used == world.requested_at + timedelta(minutes=minutes)


@then("у базі нема посилань")
def _no_links(world: World) -> None:
    assert world.db.count("document_download_links") == 0
