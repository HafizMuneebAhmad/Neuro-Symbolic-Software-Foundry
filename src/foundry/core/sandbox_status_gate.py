from pydantic import ValidationError

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.schemas.github_run import BoundWorkflowRun
from foundry.schemas.sandbox_execution import SandboxExecutionReport


class SandboxGateError(ValueError):
    pass


class SandboxStatusGate:
    @staticmethod
    def require_pass(
        run: BoundWorkflowRun,
        check: FoundryCheckRun,
    ) -> SandboxExecutionReport:
        requirement = run.state.get("requirement")
        if (
            check.binding != run.binding
            or requirement is None
            or requirement.request_id != run.binding.request_id
        ):
            raise SandboxGateError("Sandbox gate run identity mismatch.")

        reports = run.state.get("sandbox_reports", {})
        if len(reports) != 1:
            raise SandboxGateError("Expected one synchronized sandbox report.")

        (key, stored_report), = reports.items()
        if not isinstance(stored_report, SandboxExecutionReport):
            raise SandboxGateError("Invalid sandbox report type.")

        try:
            report = SandboxExecutionReport.model_validate(stored_report.model_dump())
        except ValidationError as error:
            raise SandboxGateError("Invalid sandbox report contents.") from error

        if key != str(report.task_id):
            raise SandboxGateError("Sandbox report key does not match its task ID.")

        if report.status != "passed":
            failures = ", ".join(
                f"{name}={result.status}"
                for name, result in sorted(report.checks.items())
                if result.status != "passed"
            )
            raise SandboxGateError(f"Sandbox gate blocked: {failures}")

        return report