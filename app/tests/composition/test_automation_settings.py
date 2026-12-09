"""Сервісний токен автоматизації в налаштуваннях: необов'язковий, порожній — не заданий, короткий — відмова."""

import pytest
from pydantic import ValidationError

from bootstrap.settings import Settings

PREFIX = "JOBOFFER_"
URL = "postgresql+psycopg://app:secret-in-test@localhost:5432/app"
GOOD = "Zk3pQ9vL1xT7bW5nR2mY8cD4fG6hJ0sA"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", URL)
    monkeypatch.delenv(f"{PREFIX}AUTOMATION_TOKEN", raising=False)


def test_the_token_is_not_set_by_default() -> None:
    assert Settings().automation_token is None


def test_a_blank_token_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"{PREFIX}AUTOMATION_TOKEN", "")
    assert Settings().automation_token is None


def test_a_good_token_is_read_and_stays_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(f"{PREFIX}AUTOMATION_TOKEN", GOOD)
    settings = Settings()
    assert settings.automation_token is not None
    assert settings.automation_token.get_secret_value() == GOOD
    assert GOOD not in repr(settings)


@pytest.mark.parametrize("environment", ["dev", "test", "prod"])
def test_a_short_token_is_refused_and_the_variable_is_named(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    monkeypatch.setenv(f"{PREFIX}ENVIRONMENT", environment)
    monkeypatch.setenv(f"{PREFIX}AUTOMATION_TOKEN", GOOD[:31])
    with pytest.raises(ValidationError, match="automation_token"):
        Settings()


def test_a_token_of_exactly_32_characters_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(f"{PREFIX}AUTOMATION_TOKEN", GOOD)
    assert len(GOOD) == 32
    assert Settings().automation_token is not None
