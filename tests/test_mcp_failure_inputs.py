import asyncio

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from foundry.mcp.server import create_server
from foundry.mcp.tool_access import TOKEN_META_KEY, ToolAccessPolicy


TOKEN = "phase-14-test-credential-" * 2


def test_tool_arguments_cannot_supply_authentication(tmp_path):
    policy = ToolAccessPolicy(
        token=TOKEN,
        allowed_tools=frozenset({"write_file"}),
    )
    server = create_server(
        workspace_root=tmp_path,
        allow_write=True,
        access_policy=policy,
    )

    async def run():
        async with create_connected_server_and_client_session(server) as client:
            arguments = {"path": "notes.txt", "content": "approved"}

            denied = await client.call_tool(
                "write_file",
                {**arguments, "_meta": {TOKEN_META_KEY: TOKEN}},
            )
            assert denied.isError
            assert not (tmp_path / "notes.txt").exists()

            accepted = await client.call_tool(
                "write_file",
                arguments,
                meta={TOKEN_META_KEY: TOKEN},
            )
            assert not accepted.isError
            assert (tmp_path / "notes.txt").read_bytes() == b"approved"

    asyncio.run(run())


@pytest.mark.parametrize(
    "arguments",
    [
        {"path": "../outside.txt", "content": "blocked"},
        {"path": "missing-content.txt"},
        {"path": "invalid-content.txt", "content": {"text": "wrong type"}},
    ],
    ids=["parent-traversal", "missing-content", "invalid-content-type"],
)
def test_invalid_write_has_no_filesystem_effect(tmp_path, arguments):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    server = create_server(
        workspace_root=workspace,
        allow_write=True,
        access_policy=ToolAccessPolicy(
            token=TOKEN,
            allowed_tools=frozenset({"write_file"}),
        ),
    )

    async def run():
        async with create_connected_server_and_client_session(server) as client:
            result = await client.call_tool(
                "write_file",
                arguments,
                meta={TOKEN_META_KEY: TOKEN},
            )
            assert result.isError

    asyncio.run(run())

    assert list(workspace.iterdir()) == []
    assert not (tmp_path / "outside.txt").exists()