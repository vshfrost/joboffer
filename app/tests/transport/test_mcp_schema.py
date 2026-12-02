"""Схеми й описи MCP-тулів одним знімком: будь-яка зміна імені, опису, вхідної чи вихідної схеми — видимий diff.

Оновити знімок після навмисної зміни: `UPDATE_SNAPSHOT=1 uv run pytest tests/transport/test_mcp_schema.py`."""

import json
import os
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from tests.transport.agent import PUBLIC, Agent, tokens_for

pytestmark = pytest.mark.anyio

SNAPSHOT = Path(__file__).with_name("mcp_tools.snapshot.json")


def snapshot_of(tools: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
            "output_schema": tool.output_schema,
            "annotations": (
                tool.annotations.model_dump(exclude_none=True)
                if tool.annotations
                else None
            ),
        }
        for tool in sorted(tools, key=lambda tool: tool.name)
    ]


async def test_the_tool_catalog_matches_the_snapshot(agent: Agent) -> None:
    token = (await tokens_for(agent))["access_token"]
    async with agent.authed(token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools

    actual = snapshot_of(tools)
    if os.environ.get("UPDATE_SNAPSHOT"):
        SNAPSHOT.write_text(
            json.dumps(actual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert actual == expected, (
        "схеми тулів змінилися: UPDATE_SNAPSHOT=1 і перегляньте diff"
    )
