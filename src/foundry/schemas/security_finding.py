from enum import Enum
from uuid import UUID

from pydantic import Field

from foundry.schemas.base import FoundryBaseModel


class SecuritySeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SecurityFinding(FoundryBaseModel):
    artifact_id: UUID
    file_path: str = Field(min_length=1)
    line_number: int = Field(strict=True, ge=1)
    rule_id: str = Field(min_length=1)
    severity: SecuritySeverity
    message: str = Field(min_length=1)