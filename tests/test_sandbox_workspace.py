from uuid import uuid4

import pytest

from foundry.core.sandbox_workspace import SandboxWorkspaceBuilder
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


def make_request(path: str, content: str) -> SandboxExecutionRequest:
    return SandboxExecutionRequest(
        task_id=uuid4(),
        artifacts=[
            ModuleCodeArtifact(
                task_id=uuid4(),
                module_name="counter",
                files=[GeneratedFile(file_path=path, content=content)],
            )
        ],
    )


def test_workspace_writes_exact_bytes_and_cleans_up_on_error():
    source = "def increment(x):\r\n    return x + 1\r\n"
    request = make_request("src/counter.py", source)

    with pytest.raises(RuntimeError, match="downstream failure"):
        with SandboxWorkspaceBuilder.create(request) as workspace:
            assert (workspace / "src/counter.py").read_bytes() == source.encode("utf-8")
            raise RuntimeError("downstream failure")

    assert not workspace.exists()


def test_workspace_rejects_windows_device_name():
    request = make_request("src/NUL.py", "value = 1\n")

    with pytest.raises(ValueError):
        with SandboxWorkspaceBuilder.create(request):
            pytest.fail("Invalid workspace path was accepted")