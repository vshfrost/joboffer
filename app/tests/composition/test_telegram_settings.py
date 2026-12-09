"""Імʼя Telegram-бота в налаштуваннях: необов'язкове, порожнє — не задане, з @ чи сміттям — виправлено або відмова."""

import pytest
from pydantic import ValidationError

from bootstrap.settings import Settings

PREFIX = "JOBOFFER_"
URL = "postgresql+psycopg://app:secret-in-test@localhost:5432/app"
NAME = f"{PREFIX}TELEGRAM_BOT_USERNAME"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", URL)
    monkeypatch.delenv(NAME, raising=False)


def test_the_bot_is_not_set_by_default() -> None:
    assert Settings().telegram_bot_username is None


def test_a_blank_bot_name_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(NAME, "")
    assert Settings().telegram_bot_username is None


def test_a_bot_name_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(NAME, "joboffer_bot")
    assert Settings().telegram_bot_username == "joboffer_bot"


def test_a_leading_at_sign_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(NAME, "@joboffer_bot")
    assert Settings().telegram_bot_username == "joboffer_bot"


@pytest.mark.parametrize(
    "bad",
    [
        "bot",
        "job offer_bot",
        "https://t.me/joboffer_bot",
        "joboffer_bot?start=x",
        "1joboffer_bot",
        "а" * 6,
        "a" * 33,
    ],
)
def test_a_malformed_bot_name_is_refused_and_the_variable_is_named(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    monkeypatch.setenv(NAME, bad)
    with pytest.raises(ValidationError, match="telegram_bot_username"):
        Settings()
