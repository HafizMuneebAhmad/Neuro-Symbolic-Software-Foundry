import os
from dataclasses import dataclass, field
from secrets import compare_digest
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from foundry.mcp.timed_server import TimedFastMCP


TOKEN_META_KEY = "foundry/token"


@dataclass(frozen=True)
class ToolAccessPolicy:
    token: str = field(repr=False)
    allowed_tools: frozenset[str]

    def __post_init__(self) -> None:
        if len(self.token) < 32 or not self.token.isascii():
            raise ValueError("FOUNDRY_MCP_TOKEN requires at least 32 ASCII characters.")

    @classmethod
    def from_env(cls) -> "ToolAccessPolicy":
        names = os.environ.get("FOUNDRY_MCP_ALLOWED_TOOLS", "").split(",")
        return cls(
            token=os.environ.get("FOUNDRY_MCP_TOKEN", ""),
            allowed_tools=frozenset(name.strip() for name in names if name.strip()),
        )

    def authorize(self, tool_name: str, supplied_token: object) -> None:
        if (
            not isinstance(supplied_token, str)
            or not supplied_token.isascii()
            or not compare_digest(self.token, supplied_token)
        ):
            raise ToolError("Authentication failed.")

        if tool_name not in self.allowed_tools:
            raise ToolError("Tool access denied.")


class AuthorizedFastMCP(TimedFastMCP):
    access_mode = "shared_token"

    def __init__(self, name: str, policy: ToolAccessPolicy) -> None:
        self.policy = policy
        super().__init__(name)

    def authorize_tool(self, name: str) -> None:
        meta = self.get_context().request_context.meta
        extras = meta.model_extra if meta is not None else None
        token = (extras or {}).get(TOKEN_META_KEY)
        self.policy.authorize(name, token)