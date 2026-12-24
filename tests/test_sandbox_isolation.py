from unittest.mock import Mock
from uuid import uuid4

from requests.exceptions import ReadTimeout

from foundry.core.docker_sandbox_lifecycle import DockerSandboxLifecycle
from foundry.core.sandbox_config import SandboxConfig, SandboxResourceLimits
from foundry.sandbox.check_adapter import SandboxCheckAdapter
from foundry.sandbox.execution_monitor import SandboxExecutionMonitor


def test_lifecycle_sends_isolation_and_resource_limits(tmp_path):
    client = Mock()
    limits = SandboxResourceLimits(
        cpu_cores=0.5,
        memory_bytes=128 * 1024**2,
        max_processes=24,
    )
    config = SandboxConfig(image="foundry-sandbox:local", limits=limits)
    lifecycle = DockerSandboxLifecycle(client, config)

    with lifecycle.create(["python", "--version"], workspace=tmp_path):
        options = client.containers.create.call_args.kwargs

        assert options["network_mode"] == "none"
        assert options["read_only"] is True
        assert options["user"] == "65534:65534"
        assert options["privileged"] is False
        assert options["cap_drop"] == ["ALL"]
        assert "no-new-privileges:true" in options["security_opt"]

        mount, = options["mounts"]
        assert mount["Type"] == "bind"
        assert mount["Source"] == str(tmp_path.resolve())
        assert mount["Target"] == "/workspace"
        assert mount["ReadOnly"] is True

        assert options["nano_cpus"] == 500_000_000
        assert options["mem_limit"] == limits.memory_bytes
        assert options["memswap_limit"] == limits.memory_bytes
        assert options["pids_limit"] == 24
        assert options["log_config"]["Config"] == {
            "max-size": "1m",
            "max-file": "1",
        }


def test_timeout_removes_container(tmp_path):
    client = Mock()
    container = client.containers.create.return_value
    container.wait.side_effect = ReadTimeout()

    config = SandboxConfig(image="foundry-sandbox:local")
    lifecycle = DockerSandboxLifecycle(client, config)
    adapter = SandboxCheckAdapter(lifecycle)
    monitor = SandboxExecutionMonitor(config.limits)

    result = monitor.execute(uuid4(), adapter.start("compile", tmp_path))

    assert result.status == "timed_out"
    assert result.exit_code is None
    container.start.assert_called_once_with()
    container.remove.assert_called_once_with(force=True, v=True)