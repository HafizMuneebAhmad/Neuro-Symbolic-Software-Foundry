from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from docker.models.containers import Container

from foundry.core.docker_sandbox_lifecycle import (
    DockerSandboxLifecycle,
)


class PytestSandboxAdapter:

    def __init__(
        self,
        lifecycle: DockerSandboxLifecycle,
    ) -> None:
        self._lifecycle = lifecycle

    @contextmanager
    def start(
        self,
        workspace: Path,
    ) -> Iterator[Container]:

        command = [
            "python",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
        ]

        with self._lifecycle.create(
            command,
            workspace=workspace,
        ) as container:

            container.start()

            yield container