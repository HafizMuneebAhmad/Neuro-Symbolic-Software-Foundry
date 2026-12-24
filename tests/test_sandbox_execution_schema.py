from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.sandbox_execution import (
    SandboxExecutionRequest,
    SandboxExecutionResult,
)


def test_execution_request_requires_artifacts():
    with pytest.raises(ValidationError, match="artifacts"):
        SandboxExecutionRequest(task_id=uuid4(), artifacts=[])


@pytest.mark.parametrize(
    "status, exit_code",
    [("passed", 1), ("failed", 0), ("failed", None), ("timed_out", 0)],
)
def test_result_rejects_inconsistent_exit_code(status, exit_code):
    with pytest.raises(ValidationError, match="exit code"):
        SandboxExecutionResult(
            task_id=uuid4(),
            status=status,
            exit_code=exit_code,
            duration_seconds=0.1,
        )


def test_result_preserves_output_whitespace():
    result = SandboxExecutionResult(
        task_id=uuid4(),
        status="passed",
        exit_code=0,
        stdout="  output\n",
        duration_seconds=0.1,
    )

    assert result.stdout == "  output\n"