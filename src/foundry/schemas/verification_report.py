
from enum import Enum

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from .base import FoundryBaseModel
from .agent_task import AgentRole


class VerificationStatus(str, Enum):
    PROVEN = "proven"
    COUNTEREXAMPLE_FOUND = "counterexample_found"
    UNKNOWN = "unknown"
    ERROR = "error"


class SolverStatus(str, Enum):
    SAT = "sat"
    UNSAT = "unsat"
    UNKNOWN = "unknown"


class VerificationReport(FoundryBaseModel):

    report_id: UUID = Field(default_factory=uuid4)

    task_id: UUID

    verifier: AgentRole = AgentRole.VERIFIER

    status: VerificationStatus

    solver_status: SolverStatus

    proof_certificate: str | None = None

    counterexamples: list[dict[str, Any]] = Field(
        default_factory=list
    )

    properties_checked: int = Field(ge=0)

    properties_passed: int = Field(ge=0)

    execution_time_ms: float = Field(ge=0)

    error_message: str | None = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @model_validator(mode="after")
    def validate_report(self):

        if self.properties_passed > self.properties_checked:
            raise ValueError(
                "Passed properties cannot exceed checked properties"
            )

        if self.status == VerificationStatus.PROVEN:

            if self.solver_status != SolverStatus.UNSAT:
                raise ValueError(
                    "PROVEN requires an UNSAT solver result"
                )

            if self.counterexamples:
                raise ValueError(
                    "PROVEN report cannot contain counterexamples"
                )

            if not self.proof_certificate:
                raise ValueError(
                    "PROVEN report requires a proof certificate"
                )

        if self.status == VerificationStatus.COUNTEREXAMPLE_FOUND:

            if not self.counterexamples:
                raise ValueError(
                    "Counterexample status requires counterexamples"
                )

        if self.status == VerificationStatus.ERROR:

            if not self.error_message:
                raise ValueError(
                    "ERROR report requires an error message"
                )

        return self
