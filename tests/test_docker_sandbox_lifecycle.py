from unittest.mock import Mock

import pytest
from docker import DockerClient

from foundry.core.docker_sandbox_lifecycle import DockerSandboxLifecycle
from foundry.core.sandbox_config import SandboxConfig


def test_creates_stopped_container_and_removes_it_on_error():
    client = Mock(spec=DockerClient)
    container = client.containers.create.return_value
    lifecycle = DockerSandboxLifecycle(
        client, SandboxConfig(image="foundry-sandbox:test")
    )
    command = ["python", "--version"]

    with pytest.raises(RuntimeError, match="downstream failure"):
        with lifecycle.create(command) as created:
            assert created is container
            container.remove.assert_not_called()
            raise RuntimeError("downstream failure")

    client.containers.create.assert_called_once()
    options = client.containers.create.call_args.kwargs

    assert options["image"] == "foundry-sandbox:test"
    assert options["command"] == command
    assert options["network_mode"] == "none"
    assert options["read_only"] is True
    assert options["user"] == "65534:65534"
    assert options["privileged"] is False
    assert options["cap_drop"] == ["ALL"]
    assert options["security_opt"] == ["no-new-privileges:true"]
    assert options["tmpfs"] == {
        "/tmp": "rw,noexec,nosuid,nodev,size=32m,mode=1777"
    }
    assert options["nano_cpus"] == 1_000_000_000
    assert options["mem_limit"] == options["memswap_limit"] == 256 * 1024**2
    assert options["pids_limit"] == 64