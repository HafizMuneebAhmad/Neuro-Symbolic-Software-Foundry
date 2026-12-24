import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


class SandboxWorkspaceBuilder:
    _PORTABLE_NAME = re.compile(r"[A-Za-z0-9_.-]+")

    _WINDOWS_DEVICE_NAME = re.compile(
        r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])",
        re.IGNORECASE,
    )

    @classmethod
    @contextmanager
    def create(
        cls,
        request: SandboxExecutionRequest,
    ) -> Iterator[Path]:

        files = CodeArtifactCollector.assemble(request.artifacts)

        with TemporaryDirectory(prefix="foundry-sandbox-") as temp_dir:
            workspace = Path(temp_dir) / "project"
            workspace.mkdir(mode=0o755)

            for relative_path, content in files.items():
                parts = relative_path.split("/")

                for part in parts:
                    if (
                        not cls._PORTABLE_NAME.fullmatch(part)
                        or part.endswith(".")
                        or cls._WINDOWS_DEVICE_NAME.fullmatch(
                            part.split(".", 1)[0]
                        )
                    ):
                        raise ValueError(
                            f"Unsupported workspace path: {relative_path!r}"
                        )

                destination = workspace.joinpath(*parts)
                destination.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                with destination.open("xb") as output:
                    output.write(content.encode("utf-8"))

            workspace.chmod(0o755)

            for path in workspace.rglob("*"):
                path.chmod(0o755 if path.is_dir() else 0o644)

            yield workspace