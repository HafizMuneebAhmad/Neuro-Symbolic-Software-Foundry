import asyncio
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from mcp import StdioServerParameters

from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.mcp.client import FoundryMCPClient


def test_foundry_mcp_workflow_over_stdio(tmp_path):
    subprocess.run(
        ["git", "init", "--quiet", str(tmp_path)],
        check=True,
        timeout=10,
    )

    token = "phase-14-e2e-test-token-" * 2
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "foundry.mcp.server"],
        cwd=str(Path(__file__).resolve().parents[1] / "src"),
        env={
            "FOUNDRY_WORKSPACE_ROOT": str(tmp_path),
            "FOUNDRY_ALLOW_WRITE": "1",
            "FOUNDRY_MCP_TOKEN": token,
            "FOUNDRY_MCP_ALLOWED_TOOLS": (
                "write_file,read_file,scan_security,z3_verify,git_tracked_files"
            ),
        },
    )

    async def run():
        async with FoundryMCPClient.connect(server, token=token) as client:
            orchestrator = FoundryOrchestrator(AgentRegistry(), mcp_client=client)

            async def call_ok(name, arguments=None):
                result = await orchestrator.call_tool(name, arguments)
                assert not result.isError, (name, result.content)
                assert result.structuredContent is not None, name
                return result.structuredContent

            names = {tool.name for tool in await client.list_tools()}
            assert {
                "read_file",
                "write_file",
                "scan_security",
                "z3_verify",
                "git_head",
                "git_tracked_files",
            } <= names

            path = "calculator.py"
            source = "def increment(x: int) -> int:\n    return x + 1\n"

            written = await call_ok("write_file", {"path": path, "content": source})
            assert written == {"path": path, "byte_count": len(source.encode("utf-8"))}
            assert (tmp_path / path).read_bytes() == source.encode("utf-8")

            loaded = await call_ok("read_file", {"path": path})
            assert loaded["content"] == source

            task_id = str(uuid4())
            artifact = {
                "artifact_id": str(uuid4()),
                "task_id": task_id,
                "module_name": "calculator",
                "files": [
                    {"file_path": loaded["path"], "content": loaded["content"]}
                ],
            }

            scan = await call_ok("scan_security", {"artifacts": [artifact]})
            assert scan == {"files_scanned": 1, "findings": []}

            specification_id = str(uuid4())
            plan_id = str(uuid4())
            property_id = str(uuid4())
            constraint_id = "POST-001"

            proof = await call_ok(
                "z3_verify",
                {
                    "specification": {
                        "specification_id": specification_id,
                        "task_id": task_id,
                        "constraints": [
                            {
                                "constraint_id": constraint_id,
                                "description": "The result equals the input plus one.",
                                "expression": "(= result (+ x 1))",
                                "constraint_type": "postcondition",
                                "variables": ["x", "result"],
                            }
                        ],
                    },
                    "plan": {
                        "plan_id": plan_id,
                        "specification_id": specification_id,
                        "properties": [
                            {
                                "property_id": property_id,
                                "constraint_id": constraint_id,
                                "target": {
                                    "module_name": "calculator",
                                    "file_path": path,
                                    "function_name": "increment",
                                    "parameters": ["x"],
                                },
                            }
                        ],
                    },
                    "artifacts": [artifact],
                },
            )

            assert proof["specification_id"] == specification_id
            assert proof["plan_id"] == plan_id
            check, = proof["results"]
            assert check["property_id"] == property_id
            assert check["constraint_id"] == constraint_id
            assert check["status"] == "proven"

            denied = await orchestrator.call_tool("git_head")
            assert denied.isError
            assert any(
                "Tool access denied" in getattr(item, "text", "")
                for item in denied.content
            )

            tracked = await call_ok("git_tracked_files")
            assert tracked["paths"] == []

    asyncio.run(asyncio.wait_for(run(), timeout=60))