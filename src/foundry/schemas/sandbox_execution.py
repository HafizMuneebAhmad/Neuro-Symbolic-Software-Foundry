from typing import Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator
from typing import Annotated

from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.code_artifact import ModuleCodeArtifact


SandboxOutput = Annotated[str, StringConstraints(strip_whitespace=False)]


class SandboxExecutionRequest(FoundryBaseModel):
    task_id: UUID
    artifacts: list[ModuleCodeArtifact] = Field(min_length=1)

    
SandboxReportCheck = Literal["pytest", "ruff", "mypy", "compile"]
SandboxReportStatus = Literal["passed", "failed", "timed_out", "error"]

_REQUIRED_CHECKS = frozenset({"pytest", "ruff", "mypy", "compile"})


class SandboxExecutionResult(FoundryBaseModel):
    task_id: UUID
    status: Literal["passed", "failed", "timed_out", "error"]
    exit_code: int | None = None
    stdout: SandboxOutput = ""
    stderr: SandboxOutput = ""
    duration_seconds: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_exit_code(self) -> Self:
        if self.status == "passed" and self.exit_code != 0:
            raise ValueError("Passed execution requires exit code 0")

        if self.status == "failed" and self.exit_code in (None, 0):
            raise ValueError("Failed execution requires a non-zero exit code")

        if self.status in ("timed_out", "error") and self.exit_code is not None:
            raise ValueError("Interrupted execution must omit the exit code")

        return self


class SandboxExecutionReport(FoundryBaseModel):
    task_id: UUID
    checks: dict[SandboxReportCheck, SandboxExecutionResult]

    @model_validator(mode="after")
    def validate_checks(self) -> Self:
        missing = _REQUIRED_CHECKS - self.checks.keys()

        if missing:
            raise ValueError(
                f"Missing sandbox checks: {', '.join(sorted(missing))}"
            )

        for check, result in self.checks.items():
            if result.task_id != self.task_id:
                raise ValueError(f"Task ID mismatch for sandbox check: {check}")

        return self

    @property
    def status(self) -> SandboxReportStatus:
        statuses = {result.status for result in self.checks.values()}

        if "error" in statuses:
            return "error"
        if "timed_out" in statuses:
            return "timed_out"
        if "failed" in statuses:
            return "failed"

        return "passed"
