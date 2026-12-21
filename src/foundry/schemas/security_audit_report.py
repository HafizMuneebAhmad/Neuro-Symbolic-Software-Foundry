from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import Field

from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


class SecurityAuditStatus(str, Enum):
    PASSED = "passed"
    BLOCKED = "blocked"


class SecurityAuditReport(FoundryBaseModel):
    report_id: UUID = Field(default_factory=uuid4)
    task_id: UUID
    verification_report_id: UUID

    files_scanned: int = Field(strict=True, ge=1)

    findings: tuple[SecurityFinding, ...]

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @property
    def status(self) -> SecurityAuditStatus:
        if any(
            finding.severity in (
                SecuritySeverity.HIGH,
                SecuritySeverity.CRITICAL,
            )
            for finding in self.findings
        ):
            return SecurityAuditStatus.BLOCKED

        return SecurityAuditStatus.PASSED