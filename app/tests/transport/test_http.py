"""HTTP лише як транспорт: кожен маршрут вимагає сесію і CSRF, помилки мають статус і код, чужий об'єкт — 404,
по одному щасливому запиту на маршрут. Бізнес-правила — у сценаріях Gherkin (tests/acceptance)."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar, NoReturn

import pytest
from anyio.from_thread import BlockingPortal
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.contracts.legal import LegalDoc
from bootstrap.api import container_of, create_app
from bootstrap.settings import Settings
from domain.identity.errors import (
    INVALID_CREDENTIALS_MESSAGE,
    AltchaFailed,
    CodeIncorrect,
    InvalidCredentials,
    InviteAlreadyUsed,
    NotAuthenticated,
    PasswordWeak,
    SignupExpired,
    SignupMailUnavailable,
    TooManyAttempts,
)
from domain.shared.errors import (
    Conflict,
    DomainError,
    Forbidden,
    InvalidValue,
    NotFound,
    StaleVersion,
)
from infrastructure.http.auth import CsrfFailed
from infrastructure.http.correlation import HEADER
from infrastructure.http.errors import INTERNAL_MESSAGE, NOT_FOUND_MESSAGE
from tests.support.altcha import solve_challenge
from tests.support.fake_mailbox import FakeMailbox
from tests.transport.conftest import WebFactory
from tests.transport.support import PASSWORD, User

URL = "postgresql+psycopg://x:x@localhost:1/x"  # ці тести бази не торкаються (engine лінивий)
SAFE = {"GET", "HEAD"}
CONTACTS = {
    "full_name": "Taras",
    "email": "t@example.com",
    "phone": "",
    "linkedin_url": "",
    "city": "",
    "github_url": "",
    "work_authorization": "",
}


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    status: int = 200
    json: Any = None
    params: dict[str, Any] | None = None
    seed: tuple[str, ...] = ()
    open: bool = False  # відповідає без сесії
    kind: str = "application/json"


# Посів іде по порядку в `seed`; «delete»-маршрути стоять окремими рядками з власним посівом.
ROUTES = (
    Route("GET", "/healthz", open=True),
    Route("GET", "/legal/{doc}", open=True),
    Route("GET", "/auth/providers", open=True),
    Route("GET", "/auth/challenge", open=True),
    Route(
        "POST",
        "/auth/login",
        open=True,
        json={"email": "alice@example.com", "password": PASSWORD},
    ),
    Route("GET", "/auth/me"),
    Route("POST", "/auth/logout", status=204, open=True),
    Route("GET", "/profile"),
    Route(
        "PUT",
        "/profile/target",
        json={
            "roles": ["SRE"],
            "seniority": [],
            "min_salary_eur": None,
            "target_domains": [],
        },
    ),
    Route(
        "PUT",
        "/profile/locations",
        json={
            "work_modes": ["remote"],
            "locations": [],
            "include_unknown_mode": True,
            "relocation": False,
        },
    ),
    Route(
        "PUT",
        "/profile/rules",
        json={"title_keywords": ["backend"], "title_exclude": [], "stop_words": []},
    ),
    Route("PUT", "/profile/contacts", json=CONTACTS),
    Route("GET", "/profile/telegram"),
    Route("POST", "/profile/telegram/link-code"),
    Route("DELETE", "/profile/telegram"),
    Route("PUT", "/profile/telegram/followups", json={"enabled": False}),
    Route("GET", "/jobs"),
    Route(
        "POST", "/jobs", status=201, json={"text": "Senior Python engineer. Remote."}
    ),
    Route(
        "POST",
        "/jobs/dismiss",
        status=204,
        seed=("job",),
        json={"job_ids": [1], "reason": "не цікаво"},
    ),
    Route("GET", "/jobs/{job_id}", seed=("job",)),
    Route("POST", "/jobs/{job_id}/restore", status=204, seed=("job",)),
    Route("GET", "/jobs/{job_id}/application", seed=("job", "application")),
    Route(
        "PUT", "/jobs/{job_id}/application", seed=("job",), json={"channel": "email"}
    ),
    Route(
        "POST",
        "/jobs/{job_id}/application/status",
        seed=("job", "application"),
        json={"status": "replied"},
    ),
    Route("GET", "/jobs/{job_id}/analysis", seed=("job", "analysis")),
    Route("GET", "/jobs/{job_id}/documents", seed=("job", "document")),
    Route("GET", "/jobs/{job_id}/prep", seed=("job", "topic")),
    Route("GET", "/jobs/{job_id}/interview-kit", seed=("job", "kit")),
    Route("GET", "/mail"),
    Route("GET", "/mail/settings"),
    Route("POST", "/mail/sync"),
    Route("POST", "/mail/address/rotate"),
    Route("GET", "/mail/{mail_id}", seed=("job", "application", "reply")),
    Route("GET", "/replies"),
    Route("GET", "/replies/{reply_id}", seed=("job", "application", "reply")),
    Route(
        "GET",
        "/replies/{reply_id}/preview",
        seed=("job", "application", "reply"),
        params={"type": "invitation", "job_id": 1},
    ),
    Route(
        "POST",
        "/replies/{reply_id}/review",
        seed=("job", "application", "reply"),
        json={"type": "invitation", "job_id": 1},
    ),
    Route("GET", "/facts"),
    Route("POST", "/facts", status=201, json={"kind": "skill", "text": "Python"}),
    Route("GET", "/facts/original-cv", seed=("original_cv",)),
    Route("POST", "/facts/confirm", seed=("fact_unconfirmed",), json={"fact_ids": [1]}),
    Route(
        "PUT",
        "/facts/{fact_id}",
        seed=("fact",),
        json={"kind": "skill", "text": "Rust"},
    ),
    Route("DELETE", "/facts/{fact_id}", status=204, seed=("fact",)),
    Route(
        "GET",
        "/documents/{document_id}/pdf",
        seed=("job", "document"),
        kind="application/pdf",
    ),
    Route(
        "GET",
        "/documents/download/{token}",
        seed=("job", "document", "link"),
        open=True,
        kind="application/pdf",
    ),
    Route("GET", "/photos"),
    Route("POST", "/photos", status=201),
    Route("GET", "/photos/{photo_id}.jpg", seed=("photo",), kind="image/jpeg"),
    Route("DELETE", "/photos/{photo_id}", status=204, seed=("photo",)),
    Route("GET", "/onboarding"),
    Route("POST", "/onboarding/tips/{key}/seen", status=204),
    Route("POST", "/onboarding/tips/{key}/dismiss", status=204),
    Route("GET", "/agents"),
    Route("GET", "/prompts"),
    Route("GET", "/prep/topics", seed=("job", "topic")),
    Route("GET", "/prep/topics/{topic_id}", seed=("job", "topic")),
    Route(
        "POST",
        "/prep/steps/{step_id}/done",
        seed=("job", "topic"),
        json={"note": "готово"},
    ),
    Route(
        "PUT",
        "/prep/topics/{topic_id}/ready",
        seed=("job", "topic"),
        json={"ready": True},
    ),
    Route("GET", "/sources"),
    Route("POST", "/sources/refresh", status=202),
    Route("GET", "/sources/filtered"),
    Route(
        "POST", "/sources/filtered/dismiss", seed=("filtered",), json={"numbers": [1]}
    ),
    Route(
        "POST",
        "/sources/companies",
        status=201,
        json={"platform": "greenhouse", "slug": "acme"},
    ),
    Route(
        "POST",
        "/sources/feeds",
        status=201,
        json={"source": "dou", "query": "category=python"},
    ),
    Route(
        "PATCH",
        "/sources/companies/{source_id}",
        seed=("company",),
        json={"enabled": False},
    ),
    Route("DELETE", "/sources/companies/{source_id}", status=204, seed=("company",)),
    Route(
        "PATCH", "/sources/feeds/{source_id}", seed=("feed",), json={"enabled": False}
    ),
    Route("DELETE", "/sources/feeds/{source_id}", status=204, seed=("feed",)),
)
# Реєстрація має власні налаштування (ALTCHA, скринька, запрошення): див. `test_signup_*` нижче.
SIGNUP = (
    ("GET", "/auth/signup/invite"),
    ("POST", "/auth/signup"),
    ("POST", "/auth/signup/verify"),
    ("POST", "/auth/signup/resend"),
)
KEYS = {
    "job_id": 1,
    "mail_id": 1,
    "reply_id": 1,
    "fact_id": 1,
    "document_id": 1,
    "photo_id": 1,
    "topic_id": 1,
    "step_id": 1,
    "key": "goal",
    "doc": "terms",
}


def ident(route: Route) -> str:
    return f"{route.method} {route.path}"


def plant(user: User, route: Route) -> dict[str, Any]:
    """Сідає дані маршруту й повертає значення параметрів шляху."""
    ids: dict[str, Any] = dict(KEYS)
    seeds: dict[str, Callable[[], object]] = {
        "job": user.job,
        "application": user.application,
        "analysis": user.analysis,
        "document": user.document,
        "topic": user.topic,
        "kit": user.interview_kit,
        "original_cv": user.original_cv,
        "fact": user.fact,
        "fact_unconfirmed": lambda: user.fact(confirm=False),
        "photo": user.photo,
        "filtered": user.filtered_job,
    }
    for name in route.seed:
        if name in seeds:
            seeds[name]()
        elif name == "reply":
            ids["mail_id"] = ids["reply_id"] = user.reply()
        elif name == "link":
            ids["token"] = user.download_link()
        else:
            ids["source_id"] = (
                user.company_source() if name == "company" else user.feed_source()
            )
    return ids


def request(user: User, route: Route, ids: dict[str, Any], *, csrf: bool = True) -> Any:
    headers = user.csrf if csrf and route.method not in SAFE else {}
    kwargs: dict[str, Any] = {"params": route.params, "headers": headers}
    if route.json is not None:
        kwargs["json"] = route.json
    if route.path == "/photos" and route.method == "POST":
        kwargs["files"] = {"file": ("me.jpg", *user.jpeg())}
    return user.client.request(route.method, route.path.format(**ids), **kwargs)


def test_every_route_of_the_app_is_in_a_table(alice: User) -> None:
    spec = alice.client.get("/openapi.json").json()["paths"]
    served = {f"{m.upper()} {path}" for path, ms in spec.items() for m in ms}
    listed = {ident(r) for r in ROUTES} | {f"{m} {p}" for m, p in SIGNUP}
    assert served - listed == set(), "маршрут без рядка в таблиці"
    assert listed - served == set(), "рядок таблиці без маршруту"


@pytest.mark.parametrize("route", [r for r in ROUTES if not r.open], ids=ident)
def test_a_route_without_a_session_is_401(web: WebFactory, route: Route) -> None:
    client = web()
    ids = dict(KEYS, source_id="x")
    response = client.request(
        route.method, route.path.format(**ids), json=route.json, params=route.params
    )
    assert (response.status_code, response.json()["code"]) == (401, "not_authenticated")


@pytest.mark.parametrize(
    "route",
    [r for r in ROUTES if r.method not in SAFE and r.path != "/auth/login"],
    ids=ident,
)
def test_an_unsafe_route_without_the_csrf_token_is_403(
    alice: User, route: Route
) -> None:
    ids = plant(alice, route)
    response = request(alice, route, ids, csrf=False)
    assert (response.status_code, response.json()["code"]) == (403, "csrf_failed")


@pytest.mark.parametrize("route", ROUTES, ids=ident)
def test_a_happy_request_answers_with_its_status(alice: User, route: Route) -> None:
    ids = plant(alice, route)
    response = request(alice, route, ids)
    assert response.status_code == route.status, response.text
    if route.status != 204:
        assert response.headers["content-type"].startswith(route.kind)


# --- помилки ------------------------------------------------------------------------------------------


class QuotaExceeded(Conflict):
    code: ClassVar[str] = "quota_exceeded"


class Unclassified(DomainError):
    code: ClassVar[str] = "unclassified"


ERRORS: dict[str, DomainError] = {
    "credentials": InvalidCredentials(INVALID_CREDENTIALS_MESSAGE),
    "anonymous": NotAuthenticated("Потрібен вхід"),
    "throttled": TooManyAttempts("Забагато спроб", retry_after=42),
    "csrf": CsrfFailed("Невірний CSRF-токен"),
    "challenge": AltchaFailed("Перевірку не пройдено"),
    "weak": PasswordWeak("Додай до пароля: цифру"),
    "expired": SignupExpired("Запит недійсний"),
    "code": CodeIncorrect("Невірний код", attempts_left=3),
    "used": InviteAlreadyUsed("Запрошення вже використано"),
    "mail": SignupMailUnavailable("Лист не надіслано"),
    "missing": NotFound("Нотатки 7 нема в базі"),
    "forbidden": Forbidden("Лише власник може це зробити"),
    "conflict": Conflict("Стан не дозволяє"),
    "quota": QuotaExceeded("Ліміт вичерпано"),
    "stale": StaleVersion(expected=1, actual=2),
    "invalid": InvalidValue("title", "Назва порожня"),
    "unclassified": Unclassified("Щось доменне"),
}


def _raise(name: str) -> NoReturn:
    raise ERRORS[name]


@pytest.fixture
def raising() -> TestClient:
    """Справжній застосунок з обробниками помилок і маршрутами, що кидають помилки як use cases."""
    app = create_app(Settings(environment="test", database_url=URL))
    router = APIRouter()

    @router.get("/raise/{name}")
    async def raise_domain(name: str) -> None:
        _raise(name)

    @router.get("/count")
    async def count(n: int) -> int:
        return n

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("секретна деталь")

    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("name", "status", "code"),
    [
        ("missing", 404, "not_found"),
        ("forbidden", 403, "forbidden"),
        ("conflict", 409, "conflict"),
        ("quota", 409, "quota_exceeded"),
        ("stale", 409, "stale_version"),
        ("invalid", 422, "invalid_value"),
        ("unclassified", 400, "unclassified"),
        ("credentials", 401, "invalid_credentials"),
        ("anonymous", 401, "not_authenticated"),
        ("throttled", 429, "too_many_attempts"),
        ("csrf", 403, "csrf_failed"),
        ("challenge", 422, "challenge_failed"),
        ("weak", 422, "password_weak"),
        ("expired", 422, "signup_expired"),
        ("code", 422, "code_incorrect"),
        ("used", 409, "invite_used"),
        ("mail", 503, "mail_unavailable"),
    ],
)
def test_a_domain_error_has_its_status_and_code(
    raising: TestClient, name: str, status: int, code: str
) -> None:
    response = raising.get(f"/raise/{name}")
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert response.headers[HEADER] == response.json()["correlation_id"]


def test_retry_after_and_attempts_left_ride_only_on_their_errors(
    raising: TestClient,
) -> None:
    assert raising.get("/raise/throttled").headers["Retry-After"] == "42"
    assert "Retry-After" not in raising.get("/raise/credentials").headers
    wrong = raising.get("/raise/code").json()
    assert wrong["attempts_left"] == 3
    assert [e["field"] for e in wrong["field_errors"]] == ["code"]
    assert "attempts_left" not in raising.get("/raise/expired").json()


def test_a_bad_query_and_a_crash_answer_in_the_common_shape(
    raising: TestClient,
) -> None:
    invalid = raising.get("/count", params={"n": "x"})
    crash = raising.get("/boom")

    assert (invalid.status_code, invalid.json()["code"]) == (422, "invalid_request")
    assert [e["field"] for e in invalid.json()["field_errors"]] == ["n"]
    assert (crash.status_code, crash.json()["message"]) == (500, INTERNAL_MESSAGE)
    assert "секретна деталь" not in crash.text
    assert set(crash.json()) == {"code", "message", "field_errors", "correlation_id"}


def test_a_missing_object_says_only_not_found(raising: TestClient) -> None:
    body = raising.get("/raise/missing").json()
    assert body["message"] == NOT_FOUND_MESSAGE
    assert "Нотатки 7" not in str(body)


# --- наскрізне: кореляція, документація, юридичні тексти -----------------------------------------------


@pytest.mark.parametrize("unsafe", ["", "a" * 65, "with space", "кирилиця"])
def test_a_correlation_id_is_kept_when_safe_and_replaced_when_not(
    web: WebFactory, unsafe: str
) -> None:
    client = web()
    assert (
        client.get("/healthz", headers={HEADER: "req-42.a_b"}).headers[HEADER]
        == "req-42.a_b"
    )
    replaced = client.get("/healthz", headers={HEADER.encode(): unsafe.encode()})
    assert re.fullmatch(r"[0-9a-f]{32}", replaced.headers[HEADER])


def test_docs_and_schema_are_served_in_dev_and_hidden_in_prod() -> None:
    dev = TestClient(create_app(Settings(environment="dev", database_url=URL)))
    prod = TestClient(create_app(Settings(environment="prod", database_url=URL)))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert (dev.get(path).status_code, prod.get(path).status_code) == (200, 404)


def test_legal_texts_are_public_versioned_plain_text_and_only_known_ones(
    web: WebFactory,
) -> None:
    client = web()
    for doc in ("terms", "privacy"):
        body = client.get(f"/legal/{doc}").json()
        assert sorted(body) == ["doc", "text", "version"]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\d+", body["version"])
        assert re.search(r"<[A-Za-z/!]", body["text"]) is None
    assert client.get("/legal/cookies").status_code == 404
    assert client.post("/legal/terms").status_code == 405


# --- чужі об'єкти --------------------------------------------------------------------------------------

OWNED = (
    ("GET", "/jobs/{job_id}", None),
    ("POST", "/jobs/{job_id}/restore", None),
    ("GET", "/jobs/{job_id}/application", None),
    ("PUT", "/jobs/{job_id}/application", {"channel": "email"}),
    ("GET", "/jobs/{job_id}/analysis", None),
    ("GET", "/jobs/{job_id}/documents", None),
    ("GET", "/jobs/{job_id}/prep", None),
    ("GET", "/jobs/{job_id}/interview-kit", None),
    ("GET", "/documents/{document_id}/pdf", None),
    ("GET", "/mail/{mail_id}", None),
    ("GET", "/replies/{reply_id}", None),
    ("PUT", "/facts/{fact_id}", {"kind": "skill", "text": "Rust"}),
    ("DELETE", "/facts/{fact_id}", None),
    ("GET", "/photos/{photo_id}.jpg", None),
    ("DELETE", "/photos/{photo_id}", None),
    ("GET", "/prep/topics/{topic_id}", None),
    ("POST", "/prep/steps/{step_id}/done", {"note": ""}),
    ("PUT", "/prep/topics/{topic_id}/ready", {"ready": True}),
)


def test_an_object_of_another_user_is_404_on_every_owned_route(web: WebFactory) -> None:
    owner = User(web(), "owner@example.com")
    seeded = Route(
        "GET",
        "",
        seed=(
            "job",
            "application",
            "analysis",
            "document",
            "topic",
            "reply",
            "fact",
            "photo",
        ),
    )
    ids = plant(owner, seeded)
    stranger = User(web(), "stranger@example.com")

    for method, path, body in OWNED:
        response = stranger.send(method, path.format(**ids), json=body)
        assert (response.status_code, response.json()["code"]) == (404, "not_found"), (
            method,
            path,
        )


# --- реєстрація (публічні маршрути, власні налаштування) --------------------------------------------------


@pytest.fixture
def signup(web: WebFactory) -> tuple[TestClient, FakeMailbox]:
    box = FakeMailbox()
    client = web(
        mail_transport=box.transport(),
        signup_mode="invite",
        gmail_client_id="id",
        gmail_client_secret=SecretStr("client-secret"),
        gmail_send_refresh_token=SecretStr("send-refresh"),
    )
    return client, box


def _register(client: TestClient) -> str:
    invites = container_of(client.app).invites  # type: ignore[arg-type]
    assert client.portal is not None
    invite = client.portal.call(invites.create).token
    legal = container_of(client.app).legal  # type: ignore[arg-type]
    body = {
        "email": "taras@example.com",
        "password": "Correct-Horse-9",
        "invite": invite,
        "terms_version": legal.get(LegalDoc.TERMS).version,
        "altcha": solve_challenge(**client.get("/auth/challenge").json()),
    }
    response = client.post("/auth/signup", json=body)
    assert response.status_code == 202, response.text
    return str(response.json()["signup_id"])


def test_signup_invite_check_is_public(signup: tuple[TestClient, FakeMailbox]) -> None:
    client, _ = signup
    invites = container_of(client.app).invites  # type: ignore[arg-type]
    assert client.portal is not None
    token = client.portal.call(invites.create).token
    response = client.get("/auth/signup/invite", params={"invite": token})
    assert (response.status_code, response.json()["valid"]) == (200, True)


def test_signup_then_verify_gives_a_session(
    signup: tuple[TestClient, FakeMailbox],
) -> None:
    client, box = signup
    signup_id = _register(client)
    verified = client.post(
        "/auth/signup/verify", json={"signup_id": signup_id, "code": box.codes()[-1]}
    )
    assert verified.status_code == 201
    assert client.get("/auth/me").json()["user"]["email"] == "taras@example.com"


def test_signup_resend_waits_a_minute_then_mails_a_new_code(
    signup: tuple[TestClient, FakeMailbox], portal: BlockingPortal, engine: AsyncEngine
) -> None:
    client, box = signup
    signup_id = _register(client)
    early = client.post("/auth/signup/resend", json={"signup_id": signup_id})
    assert (early.status_code, early.json()["code"]) == (429, "too_many_attempts")

    async def backdate() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE signup_requests SET sent_at = sent_at - interval '61 seconds'"
                )
            )

    portal.call(backdate)
    response = client.post("/auth/signup/resend", json={"signup_id": signup_id})
    assert response.status_code == 202
    assert len(box.codes()) == 2
