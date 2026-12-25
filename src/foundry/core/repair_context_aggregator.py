from foundry.core.counterexample_feedback_builder import CounterexampleFeedbackBuilder
from foundry.core.sandbox_failure_feedback_builder import SandboxFailureFeedbackBuilder
from foundry.core.security_finding_feedback_builder import SecurityFindingFeedbackBuilder
from foundry.core.verification_failure_classifier import VerificationFailureClassifier
from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.sandbox_execution import SandboxExecutionReport
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


class RepairContextAggregator:
    @staticmethod
    def collect(
        *,
        verification: tuple[VerificationReport, VerificationPlan] | None = None,
        security_report: SecurityAuditReport | None = None,
        sandbox_report: SandboxExecutionReport | None = None,
    ) -> list[RepairFeedback]:
        """Collect feedback from synchronized reports for one artifact revision."""
        feedback: list[RepairFeedback] = []

        if verification is not None:
            report, plan = verification

            if (
                security_report is not None
                and security_report.verification_report_id != report.report_id
            ):
                raise ValueError("Security audit references a different verification report")

            failure = VerificationFailureClassifier.classify(report)
            if failure == "counterexample":
                feedback.extend(CounterexampleFeedbackBuilder.build(report, plan))
            elif failure is not None:
                raise ValueError(f"Verification cannot supply code repair evidence: {failure}")

        if security_report is not None:
            feedback.extend(SecurityFindingFeedbackBuilder.build(security_report))

        if sandbox_report is not None:
            feedback.extend(SandboxFailureFeedbackBuilder.build(sandbox_report))

        return feedback