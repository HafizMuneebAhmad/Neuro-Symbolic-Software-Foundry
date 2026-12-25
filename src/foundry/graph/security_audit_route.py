from typing import Literal

from foundry.schemas.security_audit_report import SecurityAuditReport, SecurityAuditStatus


SecurityAuditRoute = Literal["success", "repair"]


class SecurityAuditRouter:
    @staticmethod
    def select(report: SecurityAuditReport) -> SecurityAuditRoute:
        """Select a route for the current synchronized audit report."""
        if report.status == SecurityAuditStatus.BLOCKED:
            return "repair"
        return "success"