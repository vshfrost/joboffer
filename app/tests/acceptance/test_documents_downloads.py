"""Кроки для features/documents_downloads.feature: одноразові посилання на PDF (use case
`DocumentDownloads` + in-memory адаптери з `tests.support.downloads`)."""

from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.contracts.actor import Actor
from application.contracts.documents import DownloadLinkData, PdfFileData
from domain.documents.download import DOWNLOAD_TTL
from domain.shared.errors import DomainError
from tests.support.clock import FakeClock
from tests.support.downloads import CV, LETTER, Library

scenarios("features/documents_downloads.feature")


class World:
    def __init__(self, portal: BlockingPortal, clock: FakeClock) -> None:
        self.portal = portal
        self.library = Library(clock)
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
def world(portal: BlockingPortal, clock: FakeClock) -> World:
    return World(portal, clock)


@given(parsers.parse('є користувач "{name}"'))
def _user(world: World, name: str) -> None:
    world.become(name)


@given("у нього є CV з PDF")
def _cv(world: World) -> None:
    world.portal.call(world.library.save, world.actor, CV)


@given("у нього є CV без PDF")
def _cv_without_pdf(world: World) -> None:
    world.portal.call(world.library.save, world.actor, CV, None)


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
    document = world.library.documents.documents[(world.actor.user_id, number)]
    world.portal.call(world.library.shop.output().files.write, document.id, b"%PDF")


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
