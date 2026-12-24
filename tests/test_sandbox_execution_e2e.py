import os
from contextlib import closing
from uuid import uuid4

import docker
import pytest

from foundry.core.sandbox_config import SandboxConfig
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


pytestmark = pytest.mark.skipif(
    os.environ.get("FOUNDRY_RUN_DOCKER_E2E") != "1",
    reason="Set FOUNDRY_RUN_DOCKER_E2E=1 to run real Docker tests",
)


@pytest.fixture(scope="module")
def sandbox_service():
    image = "foundry-sandbox:local"

    with closing(docker.from_env()) as client:
        client.images.get(image)
        yield SandboxExecutionService(client, SandboxConfig(image=image))


@pytest.mark.parametrize(
    ("expected_sum", "expected_status", "expected_exit_code"),
    [
        (2, "passed", 0),
        (3, "failed", 1),
    ],
)
def test_real_sandbox_execution(
    sandbox_service,
    expected_sum,
    expected_status,
    expected_exit_code,
):
    task_id = uuid4()
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="test_sandbox_sample",
        files=[
            GeneratedFile(
                file_path="test_sandbox_sample.py",
                content=(
                    "def test_addition() -> None:\n"
                    f"    assert 1 + 1 == {expected_sum}\n"
                ),
            )
        ],
    )
    request = SandboxExecutionRequest(task_id=task_id, artifacts=[artifact])

    report = sandbox_service.run(
        request,
        expected_task_id=task_id,
        expected_artifacts=[artifact],
    )

    assert report.task_id == task_id

    for name in ("compile", "ruff", "mypy"):
        result = report.checks[name]
        assert (result.status, result.exit_code) == ("passed", 0), (
            f"{name}: {result.stdout}\n{result.stderr}"
        )

    pytest_result = report.checks["pytest"]
    assert (pytest_result.status, pytest_result.exit_code) == (
        expected_status,
        expected_exit_code,
    ), f"{pytest_result.stdout}\n{pytest_result.stderr}"

    assert report.status == expected_status