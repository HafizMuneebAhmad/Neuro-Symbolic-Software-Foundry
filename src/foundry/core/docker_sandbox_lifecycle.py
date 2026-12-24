from collections.abc import Iterator
from contextlib import contextmanager, suppress

from docker import DockerClient
from docker.errors import NotFound
from docker.models.containers import Container

from foundry.core.sandbox_config import SandboxConfig

from pathlib import Path

from docker.types import Mount

from docker.types import LogConfig, Mount


class DockerSandboxLifecycle:
    def __init__(self, client: DockerClient, config: SandboxConfig) -> None:
        self._client = client
        self._config = config.model_copy(deep=True)
        
    @contextmanager
    def create(
        self,
        command: list[str],
        *,
        workspace: Path | None = None,
    ) -> Iterator[Container]:  
          
        if not command:
            raise ValueError("Container command is required")
        
        limits = self._config.limits
        options = {}

        if workspace is not None:
            workspace = workspace.resolve(strict=True)

            if not workspace.is_dir():
                raise ValueError("Invalid sandbox workspace")

            options = {
                "mounts": [
                    Mount(
                        target="/workspace",
                        source=str(workspace),
                        type="bind",
                        read_only=True,
                    )
                ],
                "working_dir": "/workspace",
                "environment": {
                    "HOME": "/tmp",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                },
            }

        container = self._client.containers.create(
            image=self._config.image,
            command=command,
            network_mode="none",
            read_only=True,
            user="65534:65534",
            privileged=False,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            tmpfs={"/tmp": "rw,noexec,nosuid,nodev,size=32m,mode=1777"},
            nano_cpus=max(1, int(limits.cpu_cores * 1_000_000_000)),
            mem_limit=limits.memory_bytes,
            memswap_limit=limits.memory_bytes,
            pids_limit=limits.max_processes,
            **options,
            tty=False,
            log_config=LogConfig(
                type=LogConfig.types.JSON,
                config={
                    "max-size": "1m",
                    "max-file": "1",
                },
            ),
        )

        try:
            yield container
        finally:
            with suppress(NotFound):
                container.remove(force=True, v=True)