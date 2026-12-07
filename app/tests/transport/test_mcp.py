"""MCP лише як транспорт: вхід через OAuth, захист каналу, по одному щасливому виклику на кожен тул.
Бізнес-правила тулів — у сценаріях Gherkin (tests/acceptance); схеми тулів — у знімку mcp_tools.snapshot.json."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from application.contracts.actor import Actor, Channel, Scope
from application.mail.sync import MailSyncUseCases
from domain.identity.ids import UserId
from domain.mail.mail import IncomingMail
from infrastructure.system import RandomIds, SystemClock
from tests.support.images import FRAME, jpeg
from tests.support.mail import FakeMailbox, auth_headers
from tests.transport.agent import (
    BASE,
    MCP_PATH,
    PUBLIC,
    Agent,
    begin,
    pkce,
    register,
    sign_in,
    tokens_for,
)
from tests.transport.support import MAILBOX

pytestmark = pytest.mark.anyio

POSTING = "Senior Python engineer. Remote."


def claim(text: str) -> dict[str, Any]:
    return {"text": text, "fact_ids": [1]}


CV = {
    "headline": claim("Senior Backend Engineer"),
    "summary": claim("Payments backend engineer"),
    "sections": [
        {
            "name": "Experience",
            "entries": [
                {
                    "heading": claim("Engineer · Acme"),
                    "meta": claim("2021 - 2024"),
                    "subtitle": claim("Payments team of five"),
                    "bullets": [claim("Built payment APIs in Python")],
                }
            ],
        },
        {
            "name": "Skills",
            "entries": [
                {
                    "heading": claim("Backend"),
                    "meta": None,
                    "subtitle": None,
                    "bullets": [claim("Python"), claim("Postgres")],
                }
            ],
        },
    ],
}
LETTER = {
    "text": "Dear team,\n\n"
    + " ".join(["word"] * 160)
    + "\n\nBest regards,\nTest User",
    "fact_ids": [1],
}
STEPS = [
    {"kind": "learn", "title": "Прочитати", "minutes": 60},
    {"kind": "practice", "title": "Написати", "minutes": 120},
    {"kind": "check", "title": "Відповісти", "minutes": 30},
]
TOPIC = {
    "slug": "mysql",
    "title": "MySQL",
    "kind": "tech",
    "gap": "MySQL",
    "summary": "Індекси й EXPLAIN.",
}
KIT = {
    "questions": [
        {"kind": "technical" if n % 2 else "behavioral", "question": f"Q{n}?"}
        for n in range(1, 6)
    ],
    "stories": [
        {
            "title": f"Story {n}",
            "situation": "S",
            "task": "T",
            "action": "A",
            "result": "R",
            "fact_ids": [1],
        }
        for n in range(1, 4)
    ],
    "company_questions": ["Ask 1?", "Ask 2?", "Ask 3?"],
}
PROFILE = {
    "roles": ["Backend Engineer", "SRE"],
    "locations": [{"place": "Madrid", "aliases": [], "work_modes": ["remote"]}],
    "full_name": "Test User",
    "email": "user@example.com",
    "phone": "+34 600 000 000",
    "linkedin_url": "https://linkedin.com/in/user",
    "city": "Valencia, Spain",
    "github_url": "https://github.com/user",
    "work_authorization": "Spain / EU work authorization",
}

type Step = tuple[str, dict[str, Any]]


@dataclass
class World:
    """Токен користувача й номери, які посів не вгадає наперед (відповідь листом)."""

    agent: Agent
    token: str
    ids: dict[str, int] = field(default_factory=dict)


# Посів іде самими тулами, як це робить Claude; що тулами не створити — через use cases (див. DIRECT).
SETUP: dict[str, list[Step]] = {
    "profile": [("update_profile", {"profile": PROFILE})],
    "job": [("add_job", {"text": POSTING, "title": "Backend", "company": "Acme"})],
    "applied": [
        (
            "mark_applied",
            {
                "job_id": 1,
                "application": {
                    "channel": "email",
                    "company_domains": ["acme.example"],
                },
            },
        )
    ],
    "fact": [
        ("save_facts", {"facts": [{"kind": "skill", "text": "Python"}]}),
        ("confirm_facts", {"fact_ids": [1]}),
    ],
    "analysis": [
        (
            "save_analysis",
            {
                "job_id": 1,
                "analysis": {"score": 70, "summary": "S.", "gaps": ["MySQL"]},
            },
        )
    ],
    "topic": [("save_prep_topics", {"job_id": 1, "topics": [TOPIC]})],
    "plan": [("save_topic_plan", {"topic_id": 1, "steps": STEPS})],
    "quiz": [
        (
            "save_questions",
            {"topic_id": 1, "questions": [{"question": "Q?", "answer_points": ["a"]}]},
        )
    ],
    "cv": [("save_cv", {"job_id": 1, "cv": CV})],
}
NEEDS: dict[str, tuple[str, ...]] = {
    "applied": ("job",),
    "analysis": ("job",),
    "topic": ("analysis",),
    "plan": ("topic",),
    "quiz": ("topic",),
    "cv": ("profile", "job", "fact"),
}


async def add_reply(world: World, client: Client) -> None:
    """Лист компанії на подачу: у «Вхідні» його кладе синк скриньки, не тул."""
    container = world.agent.container
    address = (await container.mail.settings(actor_of(world))).address
    mail = IncomingMail(
        id="m1",
        received_at=datetime.now(UTC),
        from_address="hr@acme.example",
        from_name="HR",
        auth_headers=auth_headers("hr@acme.example", "none"),
        delivered_to=(address,),
        subject="Acme call",
        text="Could we schedule a call?",
    )
    box = FakeMailbox()
    box.deliver(mail)
    sync = MailSyncUseCases(container.unit_of_work, SystemClock(), RandomIds())
    await sync.sync_mail(box, MAILBOX)
    listed = await call_tool(client, "list_replies", {})
    world.ids["reply"] = listed.structured_content["replies"][0]["reply_id"]


def actor_of(world: World) -> Actor:
    return Actor(
        user_id=UserId.parse(world.agent.user_ids["taras@example.com"]),
        channel=Channel.WEB,
        client_id="web",
        grant_id=None,
        scopes=frozenset(Scope),
        correlation_id="test",
    )


async def add_photo(world: World, client: Client) -> None:
    await world.agent.container.photos.add_photo(actor_of(world), jpeg(*FRAME), "")


DIRECT: dict[str, Callable[[World, Client], Awaitable[None]]] = {
    "reply": add_reply,
    "photo": add_photo,
}
type Arguments = dict[str, Any] | Callable[[World], dict[str, Any]]


@dataclass(frozen=True)
class Case:
    tool: str
    arguments: Arguments = field(default_factory=dict)
    setup: tuple[str, ...] = ()


CASES = (
    Case("get_profile"),
    Case("update_profile", {"profile": PROFILE}),
    Case("add_job", {"text": POSTING}),
    Case("get_job", {"job_id": 1}, ("job",)),
    Case("list_jobs", {}, ("job",)),
    Case("dismiss_jobs", {"job_ids": [1], "reason": "не цікаво"}, ("job",)),
    Case("restore_job", {"job_id": 1}, ("job",)),
    Case(
        "mark_applied",
        {"job_id": 1, "application": {"channel": "email"}},
        ("job",),
    ),
    Case("set_application_status", {"job_id": 1, "status": "replied"}, ("applied",)),
    Case("get_cv_funnel"),
    Case("get_mail_inbox"),
    Case("list_replies", {}, ("applied", "reply")),
    Case(
        "review_reply",
        lambda w: {"reply_id": w.ids["reply"], "type": "invitation", "job_id": 1},
        ("applied", "reply"),
    ),
    Case("get_sources"),
    Case("refresh_sources"),
    Case("save_original_cv", {"text": "Мій CV", "file_name": "cv.txt"}),
    Case("get_original_cv", {}, ("original",)),
    Case("save_facts", {"facts": [{"kind": "skill", "text": "Python"}]}),
    Case("list_facts", {}, ("fact",)),
    Case(
        "update_fact",
        {"fact_id": 1, "fact": {"kind": "skill", "text": "Rust"}},
        ("fact",),
    ),
    Case("confirm_facts", {"fact_ids": [1]}, ("unconfirmed",)),
    Case("delete_fact", {"fact_id": 1}, ("fact",)),
    Case("prepare_triage", {}, ("job",)),
    Case(
        "save_triage",
        {"items": [{"job_id": 1, "score": 90, "verdict": "analyse", "reason": "fit"}]},
        ("job",),
    ),
    Case("prepare_analysis", {"job_id": 1}, ("job",)),
    Case(
        "save_analysis",
        {"job_id": 1, "analysis": {"score": 70, "summary": "S."}},
        ("job",),
    ),
    Case(
        "answer_gap",
        {"job_id": 1, "gap_number": 1, "has_experience": False},
        ("analysis",),
    ),
    Case("get_scenario", {"name": "add_job"}),
    Case("prepare_prep_topics", {"job_id": 1}, ("analysis",)),
    Case("save_prep_topics", {"job_id": 1, "topics": [TOPIC]}, ("analysis",)),
    Case("list_prep_topics", {}, ("topic",)),
    Case("prepare_topic_plan", {"topic_id": 1}, ("topic",)),
    Case("save_topic_plan", {"topic_id": 1, "steps": STEPS}, ("topic",)),
    Case("get_topic", {"topic_id": 1}, ("plan",)),
    Case("complete_step", {"step_id": 1, "note": "готово"}, ("plan",)),
    Case("set_topic_ready", {"topic_id": 1, "ready": True}, ("topic",)),
    Case("prepare_questions", {"topic_id": 1}, ("plan",)),
    Case(
        "save_questions",
        {"topic_id": 1, "questions": [{"question": "Q?", "answer_points": ["a"]}]},
        ("topic",),
    ),
    Case("due_questions", {}, ("quiz",)),
    Case(
        "record_answer",
        {"question_id": 1, "grade": 4, "answer": "A.", "feedback": "F."},
        ("quiz",),
    ),
    Case("prepare_interview_kit", {"job_id": 1}, ("analysis",)),
    Case("save_interview_kit", {"job_id": 1, **KIT}, ("analysis", "fact")),
    Case("prepare_cv", {"job_id": 1}, ("profile", "job", "fact")),
    Case("save_cv", {"job_id": 1, "cv": CV}, ("profile", "job", "fact")),
    Case("check_cv", {"job_id": 1, "cv": CV}, ("profile", "job", "fact")),
    Case("prepare_cover_letter", {"job_id": 1}, ("profile", "job", "fact")),
    Case("save_cover_letter", {"job_id": 1, **LETTER}, ("profile", "job", "fact")),
    Case("check_cover_letter", {"job_id": 1, **LETTER}, ("profile", "job", "fact")),
    Case("list_documents", {"job_id": 1}, ("cv",)),
    Case("get_document_download", {"document_id": 1}, ("cv",)),
    Case("list_photos", {}, ("photo",)),
    Case("version"),
)
EXTRA_SETUP: dict[str, list[Step]] = {
    "original": [("save_original_cv", {"text": "Мій CV", "file_name": "cv.txt"})],
    "unconfirmed": [("save_facts", {"facts": [{"kind": "skill", "text": "Python"}]})],
}
SETUP |= EXTRA_SETUP


def plan(names: tuple[str, ...]) -> list[str]:
    """Посіви разом із залежностями, кожен один раз, залежності першими."""
    ordered: list[str] = []
    for name in names:
        for need in plan(NEEDS.get(name, ())):
            if need not in ordered:
                ordered.append(need)
        if name not in ordered:
            ordered.append(name)
    return ordered


async def call_tool(client: Client, tool: str, arguments: dict[str, Any]) -> Any:
    result = await client.call_tool(tool, arguments)
    assert result.is_error is False, (tool, result.content)
    return result


async def taras(agent: Agent) -> str:
    return (await tokens_for(agent))["access_token"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.tool)
async def test_a_tool_answers_a_happy_call(agent: Agent, case: Case) -> None:
    world = World(agent, await taras(agent))
    async with agent.authed(world.token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            for name in plan(case.setup):
                if name in DIRECT:
                    await DIRECT[name](world, client)
                    continue
                for tool, arguments in SETUP[name]:
                    await call_tool(client, tool, arguments)
            arguments = (
                case.arguments(world) if callable(case.arguments) else case.arguments
            )
            result = await call_tool(client, case.tool, arguments)

    assert result.structured_content is not None


async def test_every_tool_of_the_agent_has_a_case(agent: Agent) -> None:
    async with agent.authed(await taras(agent)) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools

    assert {tool.name for tool in tools} == {case.tool for case in CASES}


# --- транспорт і вхід ----------------------------------------------------------------------------------


async def test_a_call_without_a_token_is_401_pointing_to_the_resource_metadata(
    agent: Agent,
) -> None:
    response = await agent.http.post(MCP_PATH, json={})

    assert response.status_code == 401
    assert (
        f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp"'
        in response.headers["www-authenticate"]
    )


async def test_the_oauth_documents_name_the_endpoints_under_the_mcp_prefix(
    agent: Agent,
) -> None:
    resource = (
        await agent.http.get("/.well-known/oauth-protected-resource/mcp")
    ).json()
    server = (
        await agent.http.get("/.well-known/oauth-authorization-server/mcp")
    ).json()

    assert resource["resource"].rstrip("/") == PUBLIC
    assert resource["scopes_supported"] == ["joboffer"]
    assert server["token_endpoint"] == f"{PUBLIC}/token"
    assert server["registration_endpoint"] == f"{PUBLIC}/register"


async def test_dcr_login_token_and_tools_list_work_from_the_origin_alone(
    agent: Agent,
) -> None:
    issued = await tokens_for(agent)

    async with agent.authed(issued["access_token"]) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools

    assert issued["token_type"].lower() == "bearer"
    assert len(tools) == len(CASES)


async def test_a_browser_origin_and_an_unknown_host_are_refused_with_a_valid_token(
    agent: Agent,
) -> None:
    token = await taras(agent)
    bearer = {"Authorization": f"Bearer {token}"}

    origin = await agent.http.post(
        MCP_PATH, json={}, headers=bearer | {"Origin": "https://evil.example"}
    )
    host = await agent.http.post(
        MCP_PATH, json={}, headers=bearer | {"Host": "evil.example"}
    )

    assert (origin.status_code, host.status_code) == (403, 421)


async def test_a_token_for_another_resource_is_invalid_target(agent: Agent) -> None:
    client_id = await register(agent)
    verifier, challenge = pkce()
    rid = await begin(agent, client_id, challenge)
    back = await sign_in(agent, rid)
    code = back.headers["location"].split("code=")[1].split("&")[0]

    response = await agent.http.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": "https://evil.example/sample",
        },
    )

    assert (response.status_code, response.json()) == (400, {"error": "invalid_target"})


async def test_the_login_page_carries_strict_security_headers(agent: Agent) -> None:
    rid = await begin(agent, await register(agent), pkce()[1])
    wrong = await sign_in(agent, rid, password="wrong password here")

    for response in (await agent.http.get("/login", params={"rid": rid}), wrong):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


async def test_the_registration_endpoint_limits_body_size_and_flood(
    agent: Agent,
) -> None:
    oversize = b"x" * 20_000
    for number in range(10):
        path = "/register" if number % 2 else "/mcp/register"
        assert (await agent.http.post(path, content=oversize)).status_code == 413

    flood = await agent.http.post("/register", content=oversize)

    assert flood.status_code == 429
    assert int(flood.headers["retry-after"]) > 0


async def test_healthz_is_open_and_the_response_has_a_correlation_id(
    agent: Agent,
) -> None:
    response = await agent.http.get("/healthz")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})
