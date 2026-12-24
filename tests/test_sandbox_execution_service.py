from contextlib import nullcontext
from unittest.mock import Mock
from uuid import uuid4

import pytest

from foundry.core.sandbox_config import SandboxConfig
from foundry.core.sandbox_integrity import SandboxArtifactIntegrity
from foundry.core.sandbox_workspace import SandboxWorkspaceBuilder
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


@pytest.mark.parametrize("valid_identity", [True, False])
def test_execution_service(monkeypatch, tmp_path, valid_identity):
    task_id = uuid4()
    snapshot = Mock(spec=SandboxExecutionRequest, task_id=task_id)
    request = Mock(spec=SandboxExecutionRequest)
    request.model_copy.return_value = snapshot

    validate = Mock(
        side_effect=None if valid_identity else ValueError("Task mismatch")
    )
    create_workspace = Mock(return_value=nullcontext(tmp_path))

    monkeypatch.setattr(SandboxArtifactIntegrity, "validate", validate)
    monkeypatch.setattr(SandboxWorkspaceBuilder, "create", create_workspace)

    client = Mock()
    container = client.containers.create.return_value
    container.wait.return_value = {"StatusCode": 0}
    container.logs.return_value = b""

    service = SandboxExecutionService(
        client, SandboxConfig(image="foundry-sandbox:local")
    )

    if not valid_identity:
        with pytest.raises(ValueError, match="Task mismatch"):
            service.run(request, expected_task_id=task_id, expected_artifacts=[])

        create_workspace.assert_not_called()
        client.containers.create.assert_not_called()
        return

    report = service.run(
        request, expected_task_id=task_id, expected_artifacts=[]
    )

    request.model_copy.assert_called_once_with(deep=True)
    validate.assert_called_once_with(
        snapshot, expected_task_id=task_id, expected_artifacts=[]
    )
    create_workspace.assert_called_once_with(snapshot)

    assert report.task_id == task_id
    assert report.status == "passed"
    assert set(report.checks) == {"compile", "ruff", "mypy", "pytest"}
    assert container.start.call_count == 4
    assert container.remove.call_count == 4