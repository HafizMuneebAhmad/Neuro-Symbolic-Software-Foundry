from contextlib import AbstractContextManager
from time import monotonic
from typing import Literal
from uuid import UUID

from docker.errors import DockerException
from docker.models.containers import Container
from requests.exceptions import ReadTimeout, RequestException

from foundry.core.sandbox_config import SandboxResourceLimits
from foundry.schemas.sandbox_execution import SandboxExecutionResult


class SandboxExecutionMonitor:

    def __init__(self, limits: SandboxResourceLimits) -> None:
        self._limits = limits.model_copy(deep=True)

    def _decode_output(self, output: bytes) -> str:
        limit = self._limits.max_output_bytes_per_stream

        return output[-limit:].decode(
            "utf-8",
            errors="ignore",
        )

    def execute(
        self,
        task_id: UUID,
        execution: AbstractContextManager[Container],
    ) -> SandboxExecutionResult:

        started_at = monotonic()

        status: Literal["passed", "failed", "timed_out", "error"]
        status = "error"

        exit_code = None
        stdout = ""
        stderr = ""

        try:
            with execution as container:

                remaining = (
                    self._limits.timeout_seconds
                    - (monotonic() - started_at)
                )

                response = None

                if remaining > 0:
                    try:
                        response = container.wait(
                            timeout=remaining
                        )
                    except ReadTimeout:
                        pass

                if (
                    response is None
                    or monotonic() - started_at
                    >= self._limits.timeout_seconds
                ):
                    status = "timed_out"
                    stderr = "Sandbox execution timeout exceeded"

                else:
                    code = response.get("StatusCode")

                    if (
                        response.get("Error")
                        or type(code) is not int
                        or code < 0
                    ):
                        raise ValueError(
                            "Invalid Docker execution response"
                        )

                    stdout = self._decode_output(
                        container.logs(
                            stdout=True,
                            stderr=False,
                            stream=False,
                            follow=False,
                        )
                    )

                    stderr = self._decode_output(
                        container.logs(
                            stdout=False,
                            stderr=True,
                            stream=False,
                            follow=False,
                        )
                    )

                    exit_code = code
                    status = "passed" if code == 0 else "failed"

        except (
            DockerException,
            RequestException,
            OSError,
            ValueError,
        ) as exc:

            status = "error"
            exit_code = None
            stderr = (
                f"Sandbox execution error: {type(exc).__name__}"
            )

        return SandboxExecutionResult(
            task_id=task_id,
            status=status,
            exit_code=exit_code,
            stdout=stdout,
            stderr=self._decode_output(stderr.encode("utf-8")),
            duration_seconds=monotonic() - started_at,
        )