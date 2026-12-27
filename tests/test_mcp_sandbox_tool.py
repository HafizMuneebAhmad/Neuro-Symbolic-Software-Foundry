import asyncio
from unittest.mock import Mock
from uuid import uuid4

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from foundry.mcp.sandbox_tool import SandboxTool
from foundry.mcp.server import create_server
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionRequest,
    SandboxExecutionResult,
)


@pytest.fixture
def snapshot():
    task_id = uuid4()
    return SandboxExecutionRequest(
        task_id=task_id,
        artifacts=[
            ModuleCodeArtifact(
                task_id=task_id,
                module_name="calculator",
                files=[GeneratedFile(file_path="calculator.py", content="x = 1\n")],
            )
        ],
    )


def test_sandbox_returns_failed_check_and_preserves_snapshot(snapshot):
    checks = {}
    for name in ("compile", "ruff", "mypy", "pytest"):
        failed = name == "pytest"
        checks[name] = SandboxExecutionResult(
            task_id=snapshot.task_id,
            status="failed" if failed else "passed",
            exit_code=1 if failed else 0,
            duration_seconds=0.1,
        )

    service = Mock(spec_set=["run"])
    service.run.return_value = SandboxExecutionReport(
        task_id=snapshot.task_id,
        checks=checks,
    )
    server = create_server(SandboxTool(service, snapshot).register)

    snapshot.artifacts[0].files[0].content = "x = 999\n"

    _, output = asyncio.run(
        server.call_tool("run_sandbox", {"task_id": str(snapshot.task_id)})
    )

    assert output["status"] == "failed"
    assert output["report"]["checks"]["pytest"]["exit_code"] == 1

    service.run.assert_called_once()
    call = service.run.call_args
    request = call.args[0]
    expected = call.kwargs["expected_artifacts"]
    assert call.kwargs["expected_task_id"] == snapshot.task_id
    assert request.artifacts == expected
    assert request.artifacts[0] is not expected[0]
    assert expected[0].files[0].content == "x = 1\n"


def test_unknown_task_is_rejected_before_execution(snapshot):
    service = Mock(spec_set=["run"])
    server = create_server(SandboxTool(service, snapshot).register)

    with pytest.raises(ToolError, match="No sandbox snapshot"):
        asyncio.run(server.call_tool("run_sandbox", {"task_id": str(uuid4())}))

    service.run.assert_not_called()