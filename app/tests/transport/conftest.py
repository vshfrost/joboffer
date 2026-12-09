"""Транспортні тести: справжній застосунок (HTTP і MCP) на тому ж Postgres, що й сценарії Gherkin."""

from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from anyio.from_thread import BlockingPortal
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.contracts.identity import CreateUser
from bootstrap.agent import create_agent_app
from bootstrap.api import create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from infrastructure.db.engine import create_engine
from tests.support.altcha import TEST_KEY
from tests.support.core_conftest import portal
from tests.transport.agent import BASE, OTHER_PASSWORD, PASSWORD, Agent
from tests.transport.support import MAILBOX, User

__all__ = ["portal"]

type WebFactory = Callable[..., TestClient]
type UserFactory = Callable[[str], User]

CLEAN = (
    "users CASCADE",
    "oauth_clients CASCADE",
    "login_failures",
    "mail_sync_state",
    "signup_requests",
    "signup_invites",
    "signup_limits",
    "altcha_solutions",
    "mail_sends",
)


@pytest.fixture
def engine(portal: BlockingPortal, database_url: str) -> Iterator[AsyncEngine]:
    engine = create_engine(database_url)

    async def clean() -> None:
        async with engine.begin() as conn:
            for table in CLEAN:
                await conn.execute(text(f"TRUNCATE {table}"))

    portal.call(clean)
    yield engine
    portal.call(engine.dispose)


@pytest.fixture(autouse=True)
def _documents_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOBOFFER_DOCUMENTS_DIR", str(tmp_path / "documents"))


@pytest.fixture(autouse=True)
def _version_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Збірка агента несе версію у файлі VERSION (в образі його пише Dockerfile)."""
    file = tmp_path / "VERSION"
    file.write_text("v2.0.3\n", encoding="utf-8")
    monkeypatch.setenv("JOBOFFER_VERSION_FILE", str(file))


@pytest.fixture
def web(engine: AsyncEngine, database_url: str) -> Iterator[WebFactory]:
    """Фабрика клієнтів застосунку; `mail_transport` та інші налаштування — аргументами."""
    opened: list[TestClient] = []

    def factory(*, mail_transport: Any = None, **overrides: Any) -> TestClient:
        fields: dict[str, Any] = {
            "environment": "test",
            "database_url": database_url,
            "mail_address": MAILBOX,
            "altcha_hmac_key": SecretStr(TEST_KEY),
            "altcha_maxnumber": 500,
            "telegram_bot_username": "joboffer_bot",
        } | overrides
        app = create_app(Settings(**fields), mail_transport=mail_transport)
        client = TestClient(app, base_url="https://testserver")
        client.__enter__()
        opened.append(client)
        return client

    yield factory
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def alice(web: WebFactory) -> User:
    return User(web(), "alice@example.com")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def agent(engine: AsyncEngine, database_url: str) -> AsyncIterator[Agent]:
    """Агент зі стандартним набором тулів: так він і запускається; два користувачі."""
    app = create_agent_app(
        Settings(
            environment="test",
            database_url=database_url,
            web_public_url=BASE,
            mail_address=MAILBOX,
        )
    )
    container: Container = app.state.container
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=BASE
        ) as http,
    ):
        user_ids = {}
        for email, password in (
            ("taras@example.com", PASSWORD),
            ("katya@example.com", OTHER_PASSWORD),
        ):
            created = await container.identity.create_user(
                CreateUser(email=email, display_name="Користувач", password=password)
            )
            user_ids[email] = created.id
        yield Agent(app, http, container, user_ids)
