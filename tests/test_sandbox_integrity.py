from uuid import uuid4

import pytest

from foundry.core.sandbox_integrity import SandboxArtifactIntegrity
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


@pytest.fixture
def sandbox_input():
    trusted = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="counter",
        files=[GeneratedFile(file_path="counter.py", content="value = 1\n")],
    )
    request = SandboxExecutionRequest(
        task_id=uuid4(),
        artifacts=[trusted.model_copy(deep=True)],
    )
    return request, trusted


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("sandbox_task", "task ID mismatch"),
        ("content", "do not match"),
        ("coder_task", "do not match"),
        ("duplicate", "Duplicate artifact"),
    ],
)
def test_rejects_invalid_sandbox_input(sandbox_input, change, message):
    request, trusted = sandbox_input
    expected_task_id = request.task_id

    if change == "sandbox_task":
        request.task_id = uuid4()
    elif change == "content":
        request.artifacts[0].files[0].content = "value = 2\n"
    elif change == "coder_task":
        request.artifacts[0].task_id = uuid4()
    else:
        request.artifacts.append(request.artifacts[0].model_copy(deep=True))

    with pytest.raises(ValueError, match=message):
        SandboxArtifactIntegrity.validate(
            request,
            expected_task_id=expected_task_id,
            expected_artifacts=[trusted],
        )


def test_manifest_digest_survives_json_round_trip(sandbox_input):
    request, trusted = sandbox_input
    restored = SandboxExecutionRequest.model_validate_json(
        request.model_dump_json()
    )
    inputs = {
        "expected_task_id": request.task_id,
        "expected_artifacts": [trusted],
    }

    digest = SandboxArtifactIntegrity.validate(request, **inputs)

    assert len(digest) == 64
    assert SandboxArtifactIntegrity.validate(restored, **inputs) == digest