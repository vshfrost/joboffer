"""Тул версії збірки агента: `version`. Той самий рядок агент віддає в `serverInfo.version`."""

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel

from application.ports.prompts import PromptKey, Prompts
from application.ports.version import VersionSource
from infrastructure.mcp.annotations import READ

SERVER_NAME = "joboffer"


class VersionView(BaseModel):
    name: str
    version: str


def register_version_tool(
    agent: MCPServer, source: VersionSource, prompts: Prompts
) -> None:
    @agent.tool(
        name="version",
        description=prompts.get(PromptKey.MCP_TOOL_VERSION),
        annotations=READ,
    )
    async def version() -> VersionView:
        return VersionView(name=SERVER_NAME, version=source.read())
