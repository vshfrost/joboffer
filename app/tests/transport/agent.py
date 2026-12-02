"""Агент (MCP + OAuth) як ASGI-застосунок на справжньому Postgres: клієнт, токени, виклики тулів."""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult
from starlette.applications import Starlette

from bootstrap.container import Container

BASE = "http://127.0.0.1:8798"
MCP_PATH = "/mcp"
PUBLIC = f"{BASE}{MCP_PATH}"
CALLBACK = "https://claude.ai/api/mcp/auth_callback"
PASSWORD = "correct horse battery"
OTHER_PASSWORD = "another long password"


@dataclass
class Agent:
    app: Starlette
    http: httpx2.AsyncClient
    container: Container
    user_ids: dict[str, str]

    def authed(self, token: str) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=self.app),
            base_url=BASE,
            headers={"Authorization": f"Bearer {token}"},
        )


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.rstrip(b"=").decode()


def query(location: str) -> dict[str, str]:
    return {
        key: values[0] for key, values in parse_qs(urlsplit(location).query).items()
    }


async def register(agent: Agent, name: str = "Claude") -> str:
    response = await agent.http.post(
        "/register",
        json={
            "redirect_uris": [CALLBACK],
            "client_name": name,
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["client_id"])


async def begin(agent: Agent, client_id: str, challenge: str) -> str:
    """/authorize → rid із посилання на логін-гейт."""
    response = await agent.http.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": CALLBACK,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-1",
            "scope": "joboffer",
            "resource": PUBLIC,
        },
    )
    assert response.status_code == 302, response.text
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == f"{PUBLIC}/login"
    return query(response.headers["location"])["rid"]


async def sign_in(
    agent: Agent, rid: str, email: str = "taras@example.com", password: str = PASSWORD
) -> httpx2.Response:
    return await agent.http.post(
        "/login", data={"rid": rid, "email": email, "password": password}
    )


async def tokens_for(
    agent: Agent, email: str = "taras@example.com", password: str = PASSWORD
) -> dict[str, str]:
    client_id = await register(agent)
    verifier, challenge = pkce()
    rid = await begin(agent, client_id, challenge)
    back = await sign_in(agent, rid, email, password)
    assert back.status_code == 302, back.text
    params = query(back.headers["location"])
    assert params["state"] == "st-1"
    response = await agent.http.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": params["code"],
            "redirect_uri": CALLBACK,
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": PUBLIC,
        },
    )
    assert response.status_code == 200, response.text
    return {**response.json(), "client_id": client_id}


async def call(
    agent: Agent, token: str, name: str, arguments: dict[str, Any] | None = None
) -> CallToolResult:
    async with agent.authed(token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            return await client.call_tool(name, arguments or {})
