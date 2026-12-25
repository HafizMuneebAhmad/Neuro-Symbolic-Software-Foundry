from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.sandbox_execution import SandboxExecutionReport, SandboxReportCheck


class SandboxFailureFeedbackBuilder:
    _check_order: tuple[SandboxReportCheck, ...] = ("compile", "ruff", "mypy", "pytest")

    @classmethod
    def build(cls, report: SandboxExecutionReport) -> list[RepairFeedback]:
        feedback: list[RepairFeedback] = []

        for check_name in cls._check_order:
            result = report.checks[check_name]
            if result.status == "passed":
                continue

            summary = f"{check_name}: {result.status}"
            if result.exit_code is not None:
                summary += f" (exit code {result.exit_code})"

            sections = [summary]
            if result.stdout.strip():
                sections.append(f"stdout:\n{result.stdout}")
            if result.stderr.strip():
                sections.append(f"stderr:\n{result.stderr}")

            feedback.append(
                RepairFeedback(
                    source="sandbox",
                    source_task_id=report.task_id,
                    check_name=check_name,
                    message="\n".join(sections),
                )
            )

        return feedback