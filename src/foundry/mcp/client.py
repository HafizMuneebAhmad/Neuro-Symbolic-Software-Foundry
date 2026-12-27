from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, Tool

from foundry.mcp.tool_access import TOKEN_META_KEY


class FoundryMCPClient:
    def __init__(self, session: ClientSession, token: str) -> None:
        self._session = session
        self._token = token

    @classmethod
    @asynccontextmanager
    async def connect(
        cls,
        server: StdioServerParameters,
        *,
        token: str,
    ) -> AsyncIterator["FoundryMCPClient"]:
        async with stdio_client(server) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield cls(session, token)

    async def list_tools(self) -> list[Tool]:
        page = await self._session.list_tools()
        tools = list(page.tools)

        while page.nextCursor is not None:
            page = await self._session.list_tools(cursor=page.nextCursor)
            tools.extend(page.tools)

        return tools

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> CallToolResult:
        return await self._session.call_tool(
            name,
            arguments=arguments,
            meta={TOKEN_META_KEY: self._token},
        )