"""Версія збірки агента: тул `version` і `serverInfo.version` віддають те, що лежить у файлі VERSION."""

import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from tests.transport.agent import PUBLIC, Agent, tokens_for

pytestmark = pytest.mark.anyio


async def test_the_version_tool_returns_the_name_and_the_version_from_the_file(
    agent: Agent,
) -> None:
    token = (await tokens_for(agent))["access_token"]
    async with agent.authed(token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            result = await client.call_tool("version", {})

    assert result.is_error is False
    assert result.structured_content == {"name": "joboffer", "version": "v2.0.3"}


async def test_initialize_reports_the_same_version_in_server_info(
    agent: Agent,
) -> None:
    token = (await tokens_for(agent))["access_token"]
    async with agent.authed(token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            info = client.server_info

    assert info is not None
    assert (info.name, info.version) == ("joboffer", "v2.0.3")


async def test_the_version_tool_is_read_only(agent: Agent) -> None:
    token = (await tokens_for(agent))["access_token"]
    async with agent.authed(token) as authed:
        transport = streamable_http_client(PUBLIC, http_client=authed)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools

    tool = next((tool for tool in tools if tool.name == "version"), None)
    assert tool is not None
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
