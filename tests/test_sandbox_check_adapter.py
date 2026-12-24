from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from foundry.core.docker_sandbox_lifecycle import DockerSandboxLifecycle
from foundry.sandbox.check_adapter import SandboxCheckAdapter


@pytest.mark.parametrize("check", ["ruff", "mypy", "compile"])
def test_sandbox_check_execution(check, tmp_path):

    container = Mock()

    lifecycle = Mock(spec=DockerSandboxLifecycle)
    lifecycle.create.return_value = nullcontext(container)

    adapter = SandboxCheckAdapter(lifecycle)

    with adapter.start(check, tmp_path) as result:
        assert result is container
        container.start.assert_called_once()

    lifecycle.create.assert_called_once_with(
        list(adapter._COMMANDS[check]),
        workspace=tmp_path,
    )


def test_unsupported_sandbox_check(tmp_path):

    lifecycle = Mock(spec=DockerSandboxLifecycle)
    adapter = SandboxCheckAdapter(lifecycle)

    with pytest.raises(ValueError):
        with adapter.start("unknown", tmp_path):
            pass

    lifecycle.create.assert_not_called()