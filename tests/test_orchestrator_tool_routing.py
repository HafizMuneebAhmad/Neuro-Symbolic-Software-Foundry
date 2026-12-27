import asyncio
from unittest.mock import create_autospec

import pytest

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.mcp.client import FoundryMCPClient


def test_unknown_tool_is_rejected_before_client_dispatch():
    client = create_autospec(FoundryMCPClient, instance=True)
    orchestrator = FoundryOrchestrator(AgentRegistry(), mcp_client=client)

    with pytest.raises(ValueError, match="Unknown Foundry MCP tool"):
        asyncio.run(orchestrator.call_tool("unknown_tool"))

    client.call_tool.assert_not_awaited()


def test_known_tool_requires_connected_client():
    orchestrator = FoundryOrchestrator(AgentRegistry())

    with pytest.raises(RuntimeError, match="connected MCP client"):
        asyncio.run(orchestrator.call_tool("git_head"))