import asyncio
from time import perf_counter
from typing import Any
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from foundry.mcp.audit import log_tool_event


class TimedFastMCP(FastMCP):
    tool_timeout_seconds: float = 150.0
    access_mode = "unrestricted"

    def authorize_tool(self, name: str) -> None:
        pass

    async def call_tool(self, name: str, arguments: dict[str, Any]):
        call_id = uuid4()
        started = perf_counter()
        outcome = "failed"

        log_tool_event(
            call_id=call_id,
            tool=name,
            access_mode=self.access_mode,
            outcome="started",
        )

        try:
            try:
                self.authorize_tool(name)
            except ToolError:
                outcome = "denied"
                raise

            deadline = asyncio.timeout(self.tool_timeout_seconds)
            try:
                async with deadline:
                    result = await super().call_tool(name, arguments)
            except TimeoutError as error:
                if not deadline.expired():
                    raise

                outcome = "timed_out"
                raise ToolError(
                    f"Tool '{name}' exceeded its "
                    f"{self.tool_timeout_seconds:g}s deadline."
                ) from error

            outcome = "succeeded"
            return result

        except asyncio.CancelledError:
            outcome = "cancelled"
            raise

        finally:
            log_tool_event(
                call_id=call_id,
                tool=name,
                access_mode=self.access_mode,
                outcome=outcome,
                duration_ms=(perf_counter() - started) * 1000,
            )