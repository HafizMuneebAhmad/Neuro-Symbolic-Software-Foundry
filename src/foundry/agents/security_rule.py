import ast

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


@dataclass(frozen=True)
class SecurityRuleContext:
    artifact_id: UUID
    file_path: str
    source_code: str
    tree: ast.Module


class SecurityRule(ABC):

    @property
    @abstractmethod
    def rule_id(self) -> str:
        ...

    @property
    @abstractmethod
    def severity(self) -> SecuritySeverity:
        ...

    @abstractmethod
    def analyze(
        self,
        context: SecurityRuleContext,
    ) -> list[SecurityFinding]:
        ...

    def create_finding(
        self,
        context: SecurityRuleContext,
        line_number: int,
        message: str,
    ) -> SecurityFinding:

        return SecurityFinding(
            artifact_id=context.artifact_id,
            file_path=context.file_path,
            line_number=line_number,
            rule_id=self.rule_id,
            severity=self.severity,
            message=message,
        )