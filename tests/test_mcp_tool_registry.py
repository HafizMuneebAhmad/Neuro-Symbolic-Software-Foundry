import asyncio

from mcp.server.fastmcp import FastMCP

from foundry.mcp.server import create_server


def test_registered_tool_is_discoverable_only_on_its_server():
    def register_test_tools(server: FastMCP) -> None:
        @server.tool()
        def echo(message: str) -> str:
            """Return the supplied message."""
            return message

    server = create_server(register_test_tools)
    tools = asyncio.run(server.list_tools())

    assert [tool.name for tool in tools] == ["echo"]

    tool = tools[0]
    assert tool.description == "Return the supplied message."
    assert tool.inputSchema["required"] == ["message"]
    assert tool.inputSchema["properties"]["message"]["type"] == "string"

    fresh_server = create_server()
    assert asyncio.run(fresh_server.list_tools()) == []