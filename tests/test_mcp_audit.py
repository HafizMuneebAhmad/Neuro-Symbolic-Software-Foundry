import asyncio
import json
import logging

from mcp.shared.memory import create_connected_server_and_client_session

from foundry.mcp.server import create_server
from foundry.mcp.tool_access import TOKEN_META_KEY, ToolAccessPolicy


def test_audit_correlates_calls_without_logging_secrets(caplog):
    token = "private-test-token-" * 3
    payload = "private-file-content"
    policy = ToolAccessPolicy(token=token, allowed_tools=frozenset({"echo"}))

    def register(server):
        @server.tool()
        def echo(content: str) -> str:
            return content

    server = create_server(register, access_policy=policy)

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            denied = await session.call_tool("echo", {"content": payload})
            accepted = await session.call_tool(
                "echo",
                {"content": payload},
                meta={TOKEN_META_KEY: token},
            )
            assert denied.isError
            assert not accepted.isError

    with caplog.at_level(logging.INFO, logger="foundry.mcp.audit"):
        asyncio.run(run())

    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == "foundry.mcp.audit"
    ]
    events = [json.loads(message) for message in messages]

    assert [event["outcome"] for event in events] == [
        "started", "denied", "started", "succeeded"
    ]
    first, denied, second, accepted = events
    assert first["call_id"] == denied["call_id"]
    assert second["call_id"] == accepted["call_id"]
    assert first["call_id"] != second["call_id"]
    assert all(event["tool"] == "echo" for event in events)
    assert all(event["access_mode"] == "shared_token" for event in events)
    assert denied["duration_ms"] >= 0
    assert accepted["duration_ms"] >= 0
    assert all(token not in message and payload not in message for message in messages)