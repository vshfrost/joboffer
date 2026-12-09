"""HTTP для автоматизації (/automation/followups*, назовні /api/…): сервісний токен, помилки, ізоляція.

Тут лише транспорт; правило «кому пора нагадувати» — у tests/unit/domain/test_followups.py і сценаріях Gherkin.
Подачі сіються через звичайний HTTP з датою в минулому (годинник застосунку справжній), канал Telegram — через сховище.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from domain.followups.followup import FollowupChannel
from domain.identity.ids import UserId
from domain.shared.local_time import local_today
from infrastructure.db.unit_of_work import unit_of_work_factory
from tests.transport.conftest import WebFactory
from tests.transport.support import User

TOKEN = "t" * 40
WRONG = "w" * 40
WEB = "https://jobs.example.com"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
DUE = "/automation/followups/due"
SENT = "/automation/followups/sent"
LONG_AGO = (local_today(datetime.now(UTC)) - timedelta(days=30)).isoformat()


def automation(web: WebFactory, *, token: str | None = TOKEN) -> TestClient:
    secret = SecretStr(token) if token is not None else None
    return web(automation_token=secret, web_public_url=WEB)


def connect(user: User, chat_id: int | None, *, enabled: bool = True) -> None:
    async def save() -> None:
        async with unit_of_work_factory(user.container.engine)() as uow:
            await uow.followups.save_channel(
                UserId.parse(user.user_id), FollowupChannel(chat_id, enabled)
            )
            await uow.commit()

    user.call(save)


def applied(user: User, title: str = "Backend", company: str = "Acme") -> int:
    job = user.job(title, company)
    put = user.send(
        "PUT",
        f"/jobs/{job}/application",
        json={"channel": "email", "applied_on": LONG_AGO},
    )
    assert put.status_code == 200, put.text
    return job


def ready(web: WebFactory, chat_id: int = 111) -> tuple[User, TestClient]:
    """Користувач із простроченою подачею і підключеним Telegram + клієнт із сервісним токеном."""
    client = automation(web)
    user = User(client, f"user{chat_id}@example.com")
    connect(user, chat_id)
    applied(user)
    return user, client


def listing(client: TestClient) -> list[dict[str, Any]]:
    got = client.get(DUE, headers=BEARER)
    assert got.status_code == 200, got.text
    return list(got.json()["users"])


def only_item(client: TestClient) -> dict[str, Any]:
    users = listing(client)
    assert len(users) == 1
    assert len(users[0]["items"]) == 1
    return dict(users[0]["items"][0])


def status_of(user: User, job: int = 1) -> str:
    got = user.send("GET", f"/jobs/{job}/application")
    assert got.status_code == 200, got.text
    return str(got.json()["status"])


# --- токен -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", DUE, None),
        ("POST", SENT, {"action_ids": []}),
        ("POST", "/automation/followups/any-id", {"action": "snooze"}),
    ],
)
class TestToken:
    def test_no_token_is_401(
        self, web: WebFactory, method: str, path: str, body: Any
    ) -> None:
        client = automation(web)
        sent = client.request(method, path, json=body)
        assert sent.status_code == 401
        assert sent.json()["code"] == "not_authenticated"

    @pytest.mark.parametrize(
        "header",
        [
            f"Bearer {WRONG}",
            f"Bearer {TOKEN[:-1]}",
            f"Bearer {TOKEN}x",
            TOKEN,
            f"Basic {TOKEN}",
            "Bearer ",
            "",
        ],
    )
    def test_wrong_token_is_401(
        self, web: WebFactory, method: str, path: str, body: Any, header: str
    ) -> None:
        client = automation(web)
        sent = client.request(
            method, path, json=body, headers={"Authorization": header}
        )
        assert sent.status_code == 401

    def test_unset_token_is_503_whatever_is_sent(
        self, web: WebFactory, method: str, path: str, body: Any
    ) -> None:
        client = automation(web, token=None)
        for headers in ({}, BEARER, {"Authorization": "Bearer "}):
            sent = client.request(method, path, json=body, headers=headers)
            assert sent.status_code == 503
            assert sent.json()["code"] == "automation_disabled"


def test_unset_token_returns_nothing_even_with_due_applications(
    web: WebFactory,
) -> None:
    client = automation(web, token=None)
    user = User(client, "a@example.com")
    connect(user, 111)
    applied(user)
    sent = client.get(DUE, headers=BEARER)
    assert sent.status_code == 503
    assert "users" not in sent.json()


def test_the_token_does_not_open_any_other_api_route(web: WebFactory) -> None:
    client = automation(web)
    for path in ("/jobs", "/jobs/1", "/profile", "/auth/me"):
        sent = client.get(path, headers=BEARER)
        assert sent.status_code == 401, path


def test_the_token_is_not_a_csrf_or_session_for_writes(web: WebFactory) -> None:
    client = automation(web)
    sent = client.post("/jobs", json={"text": "x"}, headers=BEARER)
    assert sent.status_code in {401, 403}
    assert sent.status_code != 201


def test_a_user_session_does_not_open_automation(web: WebFactory) -> None:
    user, _ = ready(web)
    assert user.client.get(DUE).status_code == 401
    assert user.send("POST", SENT, json={"action_ids": []}).status_code == 401
    assert (
        user.send(
            "POST", "/automation/followups/any-id", json={"action": "snooze"}
        ).status_code
        == 401
    )


def test_session_and_csrf_do_not_replace_the_token(web: WebFactory) -> None:
    user, _ = ready(web)
    sent = user.client.get(DUE, headers={"Authorization": f"Bearer {WRONG}"})
    assert sent.status_code == 401


def test_responses_are_not_cached(web: WebFactory) -> None:
    _, client = ready(web)
    assert client.get(DUE, headers=BEARER).headers["cache-control"] == "no-store"


# --- GET due -------------------------------------------------------------------------------


def test_due_lists_the_application_with_its_fields_and_no_user_id(
    web: WebFactory,
) -> None:
    user, client = ready(web)
    got = client.get(DUE, headers=BEARER)
    assert got.status_code == 200
    body = got.json()
    assert list(body) == ["users"]
    group = body["users"][0]
    assert set(group) == {"chat_id", "items"}
    assert group["chat_id"] == 111
    item = group["items"][0]
    assert set(item) == {
        "action_id",
        "job_id",
        "title",
        "company",
        "days_since_applied",
        "job_url",
    }
    assert (item["job_id"], item["title"], item["company"]) == (1, "Backend", "Acme")
    assert item["days_since_applied"] == 30
    assert item["job_url"] == f"{WEB}/vacancies/1"
    assert len(item["action_id"]) >= 20
    assert user.user_id not in got.text


def test_due_is_empty_without_due_applications(web: WebFactory) -> None:
    client = automation(web)
    user = User(client, "a@example.com")
    connect(user, 111)
    job = user.job()
    user.send("PUT", f"/jobs/{job}/application", json={"channel": "email"})
    assert listing(client) == []


def test_due_skips_users_without_telegram_or_with_followup_off(
    web: WebFactory,
) -> None:
    user, client = ready(web)
    connect(user, None)
    assert listing(client) == []
    connect(user, 111, enabled=False)
    assert listing(client) == []
    connect(user, 111)
    assert len(listing(client)) == 1


def test_action_ids_are_unique_per_item(web: WebFactory) -> None:
    user, client = ready(web)
    applied(user, "Frontend", "Globex")
    ids = [item["action_id"] for item in listing(client)[0]["items"]]
    assert len(ids) == 2
    assert len(set(ids)) == 2


def test_two_users_are_grouped_apart_and_never_mixed(web: WebFactory) -> None:
    first, client = ready(web, 111)
    second = User(
        web(automation_token=SecretStr(TOKEN), web_public_url=WEB), "n@example.com"
    )
    connect(second, 222)
    applied(second, "Наталина", "Globex")
    users = {group["chat_id"]: group["items"] for group in listing(client)}
    assert sorted(users) == [111, 222]
    assert [i["title"] for i in users[111]] == ["Backend"]
    assert [i["title"] for i in users[222]] == ["Наталина"]
    assert first.user_id not in str(users)
    assert second.user_id not in str(users)


# --- POST sent -------------------------------------------------------------------------------


def test_sent_counts_the_reminder_and_hides_it_for_a_week(web: WebFactory) -> None:
    _, client = ready(web)
    item = only_item(client)
    sent = client.post(SENT, json={"action_ids": [item["action_id"]]}, headers=BEARER)
    assert sent.status_code == 200
    assert sent.json() == {"sent": 1}
    assert listing(client) == []


def test_sent_with_an_unknown_id_is_422_at_the_field_and_changes_nothing(
    web: WebFactory,
) -> None:
    _, client = ready(web)
    item = only_item(client)
    sent = client.post(
        SENT, json={"action_ids": [item["action_id"], "nope"]}, headers=BEARER
    )
    assert sent.status_code == 422
    assert sent.json()["code"] == "invalid_fields"
    assert sent.json()["field_errors"][0]["field"] == "action_ids.1"
    assert only_item(client)["action_id"] == item["action_id"]


def test_sent_twice_for_one_id_is_409_and_counts_once(web: WebFactory) -> None:
    _, client = ready(web)
    item = only_item(client)
    body = {"action_ids": [item["action_id"]]}
    assert client.post(SENT, json=body, headers=BEARER).status_code == 200
    again = client.post(SENT, json=body, headers=BEARER)
    assert again.status_code == 409
    assert again.json()["code"] == "action_sent"


def test_sent_rejects_a_malformed_body(web: WebFactory) -> None:
    client = automation(web)
    for body in ({}, {"action_ids": "x"}, {"action_ids": [], "extra": 1}):
        assert client.post(SENT, json=body, headers=BEARER).status_code == 422


# --- POST action -----------------------------------------------------------------------------


def act(client: TestClient, action_id: str, action: str) -> httpx2.Response:
    return client.post(
        f"/automation/followups/{action_id}", json={"action": action}, headers=BEARER
    )


def test_rejected_moves_the_status(web: WebFactory) -> None:
    user, client = ready(web)
    item = only_item(client)
    done = act(client, item["action_id"], "rejected")
    assert done.status_code == 200
    assert done.json() == {"action": "rejected", "job_id": 1, "status": "rejected"}
    assert status_of(user) == "rejected"
    assert listing(client) == []


def test_rejected_that_is_not_allowed_is_409_and_changes_nothing(
    web: WebFactory,
) -> None:
    user, client = ready(web)
    item = only_item(client)
    moved = user.send(
        "POST", "/jobs/1/application/status", json={"status": "withdrawn"}
    )
    assert moved.status_code == 200, moved.text
    refused = act(client, item["action_id"], "rejected")
    assert refused.status_code == 409
    assert refused.json()["code"] == "transition_not_allowed"
    assert status_of(user) == "withdrawn"
    # id не «згорів»: дію, що вдається, ним ще можна виконати
    assert act(client, item["action_id"], "snooze").status_code == 200


def test_snooze_hides_the_application(web: WebFactory) -> None:
    _, client = ready(web)
    item = only_item(client)
    done = act(client, item["action_id"], "snooze")
    assert done.status_code == 200
    assert done.json() == {"action": "snooze", "job_id": 1, "status": "applied"}
    assert listing(client) == []


def test_followed_up_hides_the_application_for_a_new_week(web: WebFactory) -> None:
    _, client = ready(web)
    item = only_item(client)
    done = act(client, item["action_id"], "followed_up")
    assert done.status_code == 200
    assert done.json() == {"action": "followed_up", "job_id": 1, "status": "applied"}
    assert listing(client) == []


def test_unknown_action_is_422_at_the_action_field_and_changes_nothing(
    web: WebFactory,
) -> None:
    _, client = ready(web)
    item = only_item(client)
    bad = act(client, item["action_id"], "dance")
    assert bad.status_code == 422
    assert bad.json()["field_errors"][0]["field"] == "action"
    assert act(client, item["action_id"], "snooze").status_code == 200


def test_a_missing_or_extra_body_field_is_422(web: WebFactory) -> None:
    _, client = ready(web)
    item = only_item(client)
    path = f"/automation/followups/{item['action_id']}"
    for body in ({}, {"action": "snooze", "extra": 1}):
        assert client.post(path, json=body, headers=BEARER).status_code == 422


def test_the_same_action_id_twice_is_409_and_changes_nothing(web: WebFactory) -> None:
    user, client = ready(web)
    item = only_item(client)
    assert act(client, item["action_id"], "snooze").status_code == 200
    again = act(client, item["action_id"], "rejected")
    assert again.status_code == 409
    assert again.json()["code"] == "action_used"
    assert status_of(user) == "applied"


def test_an_unknown_action_id_is_404(web: WebFactory) -> None:
    client = automation(web)
    missing = act(client, "no-such-action", "snooze")
    assert missing.status_code == 404


def test_one_users_action_id_changes_only_that_users_application(
    web: WebFactory,
) -> None:
    first, client = ready(web, 111)
    second = User(
        web(automation_token=SecretStr(TOKEN), web_public_url=WEB), "n@example.com"
    )
    connect(second, 222)
    applied(second, "Наталина", "Globex")
    by_chat = {group["chat_id"]: group["items"][0] for group in listing(client)}
    assert act(client, by_chat[222]["action_id"], "rejected").status_code == 200
    assert status_of(second) == "rejected"
    assert status_of(first) == "applied"
    assert [group["chat_id"] for group in listing(client)] == [111]
