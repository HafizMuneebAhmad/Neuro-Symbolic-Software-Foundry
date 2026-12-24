from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from docker.models.containers import Container

from foundry.core.docker_sandbox_lifecycle import DockerSandboxLifecycle


SandboxCheck = Literal["ruff", "mypy", "compile"]


class SandboxCheckAdapter:

    _COMMANDS: dict[SandboxCheck, tuple[str, ...]] = {
        "ruff": (
            "ruff",
            "check",
            "--isolated",
            "--no-cache",
            "--no-respect-gitignore",
            "--extend-ignore=EXE002",
            "/workspace",
        ),
        "mypy": (
            "python",
            "-I",
            "-B",
            "-m",
            "mypy",
            "--config-file=",
            "--no-incremental",
            "--cache-dir=/dev/null",
            "--check-untyped-defs",
            "/workspace",
        ),
        "compile": (
            "python",
            "-I",
            "-B",
            "-X",
            "pycache_prefix=/tmp/pycache",
            "-m",
            "compileall",
            "-q",
            "/workspace",
        ),
    }

    def __init__(
        self,
        lifecycle: DockerSandboxLifecycle,
    ) -> None:
        self._lifecycle = lifecycle

    @contextmanager
    def start(
        self,
        check: SandboxCheck,
        workspace: Path,
    ) -> Iterator[Container]:

        command = self._COMMANDS.get(check)

        if command is None:
            raise ValueError(f"Unsupported sandbox check: {check}")

        with self._lifecycle.create(
            list(command),
            workspace=workspace,
        ) as container:

            container.start()

            yield container