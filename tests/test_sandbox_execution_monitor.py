from contextlib import nullcontext
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from docker.errors import APIError
from requests.exceptions import ReadTimeout

from foundry.core.sandbox_config import SandboxResourceLimits
from foundry.sandbox.execution_monitor import SandboxExecutionMonitor


@pytest.mark.parametrize(
    "exit_code, expected_status",
    [
        (0, "passed"),
        (1, "failed"),
    ],
)
def test_exit_code_handling(exit_code, expected_status):

    container = Mock()
    container.wait.return_value = {"StatusCode": exit_code}
    container.logs.side_effect = [b"output", b"error"]

    monitor = SandboxExecutionMonitor(SandboxResourceLimits())

    result = monitor.execute(uuid4(), nullcontext(container))

    assert result.status == expected_status
    assert result.exit_code == exit_code
    assert result.stdout == "output"
    assert result.stderr == "error"


def test_execution_timeout():

    container = Mock()
    container.wait.side_effect = ReadTimeout()

    execution = MagicMock()
    execution.__enter__.return_value = container

    monitor = SandboxExecutionMonitor(SandboxResourceLimits())

    result = monitor.execute(uuid4(), execution)

    assert result.status == "timed_out"
    assert result.exit_code is None

    execution.__exit__.assert_called_once()


def test_output_limits():

    container = Mock()
    container.wait.return_value = {"StatusCode": 0}
    container.logs.side_effect = [b"a" * 100, b"b" * 100]

    limits = SandboxResourceLimits(
        max_output_bytes_per_stream=10
    )

    monitor = SandboxExecutionMonitor(limits)

    result = monitor.execute(uuid4(), nullcontext(container))

    assert len(result.stdout.encode("utf-8")) == 10
    assert len(result.stderr.encode("utf-8")) == 10


def test_docker_execution_error():

    container = Mock()
    container.wait.side_effect = APIError("Docker failure")

    monitor = SandboxExecutionMonitor(SandboxResourceLimits())

    result = monitor.execute(uuid4(), nullcontext(container))

    assert result.status == "error"
    assert result.exit_code is None