from contextlib import nullcontext
from unittest.mock import Mock

from foundry.core.docker_sandbox_lifecycle import (
    DockerSandboxLifecycle,
)
from foundry.sandbox.pytest_adapter import (
    PytestSandboxAdapter,
)


def test_pytest_adapter_starts_container(tmp_path):

    container = Mock()

    lifecycle = Mock(spec=DockerSandboxLifecycle)
    lifecycle.create.return_value = nullcontext(container)

    adapter = PytestSandboxAdapter(lifecycle)

    with adapter.start(tmp_path) as result:
        assert result is container
        container.start.assert_called_once()

    lifecycle.create.assert_called_once_with(
        [
            "python",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
        ],
        workspace=tmp_path,
    )