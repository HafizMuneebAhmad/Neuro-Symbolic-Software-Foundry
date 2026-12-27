import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from foundry.mcp.timed_server import TimedFastMCP


def test_deadline_cancels_handler_and_runs_cleanup():
    async def run():
        server = TimedFastMCP("timeout-test")
        server.tool_timeout_seconds = 0.05
        cleaned_up = asyncio.Event()

        @server.tool()
        async def wait_forever() -> str:
            try:
                await asyncio.Event().wait()
                return "done"
            finally:
                cleaned_up.set()

        with pytest.raises(ToolError, match="exceeded"):
            await server.call_tool("wait_forever", {})

        assert cleaned_up.is_set()

    asyncio.run(run())


def test_caller_cancellation_propagates_to_handler():
    async def run():
        server = TimedFastMCP("cancel-test")
        started = asyncio.Event()
        cleaned_up = asyncio.Event()

        @server.tool()
        async def wait_forever() -> str:
            started.set()
            try:
                await asyncio.Event().wait()
                return "done"
            finally:
                cleaned_up.set()

        task = asyncio.create_task(server.call_tool("wait_forever", {}))
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

        assert cleaned_up.is_set()

    asyncio.run(run())