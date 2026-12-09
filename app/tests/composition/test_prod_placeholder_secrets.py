"""Prod-гард: заглушка `change-me` з infra/.env.prod.example не проходить як секрет."""

import pytest
from pydantic import ValidationError

from bootstrap.settings import Settings

PREFIX = "JOBOFFER_"
URL = "postgresql+psycopg://app:secret-in-test@localhost:5432/app"
WEB = "https://jobs.example.com"
PLACEHOLDER = "change-me-at-least-32-characters-long"
REAL = "Zk3pQ9vL1xT7bW5nR2mY8cD4fG6hJ0sA"
GOOGLE = {
    "GOOGLE_CLIENT_ID": "client-id",
    "GOOGLE_CLIENT_SECRET": REAL,
    "GOOGLE_REDIRECT_URI": f"{WEB}/api/auth/google/callback",
    "AUTH_STATE_SECRET": REAL,
}
SECRETS = [
    "AUTH_STATE_SECRET",
    "ALTCHA_HMAC_KEY",
    "AUTOMATION_TOKEN",
    "GOOGLE_CLIENT_SECRET",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_REFRESH_TOKEN",
    "GMAIL_SEND_REFRESH_TOKEN",
]


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", URL)


def build(monkeypatch: pytest.MonkeyPatch, environment: str, **values: str) -> Settings:
    monkeypatch.setenv(f"{PREFIX}ENVIRONMENT", environment)
    for name, value in {**GOOGLE, "ALTCHA_HMAC_KEY": REAL, **values}.items():
        monkeypatch.setenv(f"{PREFIX}{name}", value)
    return Settings()


@pytest.mark.parametrize("name", SECRETS)
def test_prod_refuses_a_placeholder_secret_and_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    with pytest.raises(ValidationError, match=f"{PREFIX}{name}"):
        build(monkeypatch, "prod", **{name: PLACEHOLDER})


@pytest.mark.parametrize("value", ["change-me", "CHANGE-ME", f"x{PLACEHOLDER}x"])
def test_prod_refuses_a_value_equal_to_or_containing_the_placeholder(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    with pytest.raises(ValidationError, match=f"{PREFIX}GMAIL_CLIENT_SECRET"):
        build(monkeypatch, "prod", GMAIL_CLIENT_SECRET=value)


@pytest.mark.parametrize("environment", ["dev", "test", "staging"])
def test_placeholder_secrets_start_outside_prod(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    settings = build(monkeypatch, environment, **dict.fromkeys(SECRETS, PLACEHOLDER))

    assert settings.environment == environment


def test_real_random_secrets_start_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = build(
        monkeypatch,
        "prod",
        **dict.fromkeys(SECRETS, REAL),
        WEB_PUBLIC_URL=WEB,
        AGENT_ALLOWED_HOSTS='["jobs.example.com"]',
    )

    assert settings.environment == "prod"
