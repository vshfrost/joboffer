"""HTTP прив'язки Telegram: сторінка профілю (сесія + CSRF) і маршрут бота (сервісний токен).

Тут лише транспорт: статуси, коди, форма тіл, ізоляція користувачів. Правила коду (строк, одноразовість, конфлікти)
перевіряють сценарії Gherkin (tests/acceptance/features/telegram_link.feature). Сесія й CSRF усіх маршрутів
профілю — у tests/transport/test_http.py (таблиця маршрутів).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.transport.conftest import WebFactory
from tests.transport.support import User
from tests.transport.test_automation_http import (
    BEARER,
    TOKEN,
    WEB,
    WRONG,
    applied,
    listing,
)

BOT = "joboffer_bot"
STATE = "/profile/telegram"
CODE = "/profile/telegram/link-code"
FOLLOWUPS = "/profile/telegram/followups"
LINK = "/automation/telegram/link"


def client_for(web: WebFactory, **overrides: Any) -> TestClient:
    return web(
        automation_token=SecretStr(TOKEN),
        web_public_url=WEB,
        telegram_bot_username=BOT,
        **overrides,
    )


def person(web: WebFactory, email: str = "bohdan@example.com") -> User:
    return User(client_for(web), email)


def request_code(user: User) -> dict[str, Any]:
    made = user.send("POST", CODE)
    assert made.status_code == 200, made.text
    return dict(made.json())


def bot_links(
    user: User,
    code: str,
    chat_id: int,
    username: str | None = None,
    *,
    headers: dict[str, str] = BEARER,
) -> Any:
    body: dict[str, Any] = {"code": code, "chat_id": chat_id}
    if username is not None:
        body["username"] = username
    return user.client.post(LINK, json=body, headers=headers)


def connect(user: User, chat_id: int, username: str | None = None) -> None:
    linked = bot_links(user, request_code(user)["code"], chat_id, username)
    assert linked.status_code == 200, linked.text


def state(user: User) -> dict[str, Any]:
    got = user.send("GET", STATE)
    assert got.status_code == 200, got.text
    return dict(got.json())


def chats_due(user: User) -> list[int]:
    return [group["chat_id"] for group in listing(user.client)]


# --- GET /profile/telegram ------------------------------------------------------------------------


def test_a_new_user_sees_telegram_not_connected_and_followups_on(
    web: WebFactory,
) -> None:
    assert state(person(web)) == {
        "status": "not_connected",
        "bot_configured": True,
        "expires_at": None,
        "username": None,
        "followups_enabled": True,
    }


def test_the_state_is_never_cached(web: WebFactory) -> None:
    got = person(web).send("GET", STATE)
    assert got.headers["cache-control"] == "no-store"


def test_without_a_bot_the_state_says_it_is_not_configured(web: WebFactory) -> None:
    user = User(web(telegram_bot_username=None), "nobot@example.com")
    assert state(user)["bot_configured"] is False


def test_a_waiting_code_shows_its_expiry_but_never_the_code(web: WebFactory) -> None:
    user = person(web)
    made = request_code(user)
    shown = state(user)
    assert shown["status"] == "pending"
    assert shown["expires_at"] == made["expires_at"]
    assert made["code"] not in str(shown)


def test_a_connected_user_sees_the_username(web: WebFactory) -> None:
    user = person(web)
    connect(user, 111, "bohdan_k")
    assert state(user) == {
        "status": "connected",
        "bot_configured": True,
        "expires_at": None,
        "username": "bohdan_k",
        "followups_enabled": True,
    }


# --- POST /profile/telegram/link-code ----------------------------------------------------------------


def test_a_link_code_comes_with_a_bot_link_and_lives_fifteen_minutes(
    web: WebFactory,
) -> None:
    before = datetime.now(UTC)
    made = request_code(person(web))
    expires = datetime.fromisoformat(made["expires_at"])
    assert (
        timedelta(minutes=14, seconds=50)
        < expires - before
        <= timedelta(minutes=15, seconds=10)
    )
    assert made["url"] == f"https://t.me/{BOT}?start={made['code']}"
    assert len(made["code"]) >= 43


def test_the_link_code_response_is_never_cached(web: WebFactory) -> None:
    made = person(web).send("POST", CODE)
    assert made.headers["cache-control"] == "no-store"


def test_every_request_gives_a_new_unpredictable_code(web: WebFactory) -> None:
    user = person(web)
    codes = {request_code(user)["code"] for _ in range(5)}
    assert len(codes) == 5


def test_without_a_bot_the_link_code_is_503_with_a_clear_message(
    web: WebFactory,
) -> None:
    user = User(web(telegram_bot_username=None), "nobot@example.com")
    made = user.send("POST", CODE)
    assert made.status_code == 503
    assert made.json()["code"] == "telegram_not_configured"
    assert "бот" in made.json()["message"].lower()
    assert state(user)["status"] == "not_connected"


def test_a_new_code_cancels_the_previous_one(web: WebFactory) -> None:
    user = person(web)
    first = request_code(user)
    second = request_code(user)
    old = bot_links(user, first["code"], 111)
    assert (old.status_code, old.json()["code"]) == (410, "link_code_gone")
    assert state(user)["status"] == "pending"
    assert bot_links(user, second["code"], 111).status_code == 200


# --- POST /automation/telegram/link: токен --------------------------------------------------------------


def test_the_link_route_without_a_configured_token_is_503(web: WebFactory) -> None:
    client = web(automation_token=None, telegram_bot_username=BOT)
    sent = client.post(LINK, json={"code": "x", "chat_id": 1}, headers=BEARER)
    assert (sent.status_code, sent.json()["code"]) == (503, "automation_disabled")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": f"Bearer {WRONG}"}, {"Authorization": TOKEN}],
)
def test_the_link_route_with_a_missing_or_wrong_token_is_401(
    web: WebFactory, headers: dict[str, str]
) -> None:
    user = person(web)
    code = request_code(user)["code"]
    sent = bot_links(user, code, 111, headers=headers)
    assert (sent.status_code, sent.json()["code"]) == (401, "not_authenticated")
    assert state(user)["status"] == "pending"


def test_a_user_session_alone_does_not_open_the_link_route(web: WebFactory) -> None:
    user = person(web)
    code = request_code(user)["code"]
    sent = user.send("POST", LINK, json={"code": code, "chat_id": 111})
    assert sent.status_code == 401
    assert state(user)["status"] == "pending"


# --- POST /automation/telegram/link: результат ------------------------------------------------------------


def test_the_bot_links_a_chat_to_the_owner_of_the_code(web: WebFactory) -> None:
    user = person(web)
    linked = bot_links(user, request_code(user)["code"], 111, "bohdan_k")
    assert linked.status_code == 200
    assert linked.json() == {"linked": True}
    assert linked.headers["cache-control"] == "no-store"
    assert state(user)["status"] == "connected"
    assert state(user)["username"] == "bohdan_k"


def test_the_username_is_optional_and_a_leading_at_is_dropped(web: WebFactory) -> None:
    anonymous, named = person(web, "a@example.com"), person(web, "n@example.com")
    connect(anonymous, 111)
    connect(named, 222, "@natalia")
    assert state(anonymous)["username"] is None
    assert state(named)["username"] == "natalia"


def test_an_unknown_code_is_404(web: WebFactory) -> None:
    user = person(web)
    linked = bot_links(user, "no-such-code", 111)
    assert (linked.status_code, linked.json()["code"]) == (404, "not_found")


def test_a_used_code_is_410_and_changes_nothing(web: WebFactory) -> None:
    user = person(web)
    applied(user)
    code = request_code(user)["code"]
    assert bot_links(user, code, 111, "bohdan_k").status_code == 200
    again = bot_links(user, code, 222, "intruder")
    assert (again.status_code, again.json()["code"]) == (410, "link_code_gone")
    assert (state(user)["status"], state(user)["username"]) == ("connected", "bohdan_k")
    assert chats_due(user) == [111]


def test_a_chat_of_another_user_is_409_and_changes_nothing(web: WebFactory) -> None:
    first, second = person(web, "a@example.com"), person(web, "b@example.com")
    connect(first, 111, "first_user")
    code = request_code(second)["code"]
    clash = bot_links(second, code, 111, "second_user")
    assert (clash.status_code, clash.json()["code"]) == (409, "chat_already_linked")
    assert (state(first)["status"], state(first)["username"]) == (
        "connected",
        "first_user",
    )
    assert state(second)["status"] == "pending"
    assert bot_links(second, code, 222, "second_user").status_code == 200


def test_the_same_user_linking_the_same_chat_again_is_200(web: WebFactory) -> None:
    user = person(web)
    connect(user, 111, "bohdan_k")
    again = bot_links(user, request_code(user)["code"], 111, "bohdan_new")
    assert again.status_code == 200
    assert state(user)["username"] == "bohdan_new"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"chat_id": 1}, "code"),
        ({"code": "x"}, "chat_id"),
        ({"code": "x", "chat_id": "abc"}, "chat_id"),
        ({"code": "x", "chat_id": 0}, "chat_id"),
        ({"code": "x", "chat_id": -100123}, "chat_id"),
        ({"code": "x", "chat_id": 2**63}, "chat_id"),
        ({"code": "", "chat_id": 1}, "code"),
        ({"code": "x", "chat_id": 1, "username": "bad name"}, "username"),
        ({"code": "x", "chat_id": 1, "extra": True}, "extra"),
    ],
)
def test_a_malformed_link_body_is_422_at_the_field(
    web: WebFactory, body: dict[str, Any], field: str
) -> None:
    user = person(web)
    sent = user.client.post(LINK, json=body, headers=BEARER)
    assert sent.status_code == 422
    assert field in {error["field"] for error in sent.json()["field_errors"]}


# --- DELETE /profile/telegram, PUT /profile/telegram/followups -------------------------------------------


def test_disconnecting_returns_the_new_state_and_drops_the_user_from_the_due_list(
    web: WebFactory,
) -> None:
    user = person(web)
    connect(user, 111, "bohdan_k")
    applied(user)
    assert chats_due(user) == [111]
    gone = user.send("DELETE", STATE)
    assert gone.status_code == 200
    assert gone.json()["status"] == "not_connected"
    assert gone.json()["username"] is None
    assert state(user)["status"] == "not_connected"
    assert chats_due(user) == []


def test_disconnecting_when_not_connected_is_not_an_error(web: WebFactory) -> None:
    gone = person(web).send("DELETE", STATE)
    assert (gone.status_code, gone.json()["status"]) == (200, "not_connected")


def test_the_followups_switch_moves_the_user_out_of_and_back_into_the_due_list(
    web: WebFactory,
) -> None:
    user = person(web)
    connect(user, 111)
    applied(user)
    off = user.send("PUT", FOLLOWUPS, json={"enabled": False})
    assert off.status_code == 200
    assert off.json()["followups_enabled"] is False
    assert off.json()["status"] == "connected"
    assert chats_due(user) == []
    on = user.send("PUT", FOLLOWUPS, json={"enabled": True})
    assert on.json()["followups_enabled"] is True
    assert chats_due(user) == [111]


@pytest.mark.parametrize(
    "body", [{}, {"enabled": "maybe"}, {"enabled": None}, {"enabled": True, "x": 1}]
)
def test_a_malformed_followups_body_is_422(
    web: WebFactory, body: dict[str, Any]
) -> None:
    sent = person(web).send("PUT", FOLLOWUPS, json=body)
    assert sent.status_code == 422


# --- ізоляція ------------------------------------------------------------------------------------------


def test_a_user_neither_sees_nor_changes_the_telegram_of_another(
    web: WebFactory,
) -> None:
    first, second = person(web, "a@example.com"), person(web, "b@example.com")
    connect(first, 111, "first_user")
    assert state(second)["status"] == "not_connected"
    assert state(second)["username"] is None
    second.send("DELETE", STATE)
    second.send("PUT", FOLLOWUPS, json={"enabled": False})
    seen = state(first)
    assert (seen["status"], seen["username"], seen["followups_enabled"]) == (
        "connected",
        "first_user",
        True,
    )
    assert state(second)["followups_enabled"] is False


def test_a_code_binds_the_chat_to_its_owner_whoever_the_bot_talks_about(
    web: WebFactory,
) -> None:
    first, second = person(web, "a@example.com"), person(web, "b@example.com")
    bot_links(second, request_code(first)["code"], 111, "first_user")
    assert state(first)["status"] == "connected"
    assert state(second)["status"] == "not_connected"
