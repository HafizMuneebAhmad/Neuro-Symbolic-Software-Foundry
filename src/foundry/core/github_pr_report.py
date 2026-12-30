from github import Github

from foundry.core.github_check_runs import FoundryCheckRun
from foundry.core.human_approval_gate import HumanApprovalGate
from foundry.core.sandbox_status_gate import SandboxStatusGate
from foundry.core.security_audit_status_gate import SecurityAuditStatusGate
from foundry.core.verification_status_gate import VerificationStatusGate
from foundry.schemas.github_run import BoundWorkflowRun


class GitHubPRReportPublisher:
    def __init__(self, client: Github) -> None:
        self.client = client

    @staticmethod
    def _report_body(run: BoundWorkflowRun, check: FoundryCheckRun) -> str:
        lines = [
            "### Foundry governance report",
            "",
            f"Evaluated commit `{run.binding.commit_sha}`",
            f"Request `{run.binding.request_id}` · Check run `{check.check_run_id}`",
            "",
            "| Gate | Result |",
            "| --- | --- |",
        ]

        gates = (
            ("Verification", VerificationStatusGate.require_pass),
            ("Sandbox tests", SandboxStatusGate.require_pass),
            ("Security audit", SecurityAuditStatusGate.require_pass),
            ("Human approval", HumanApprovalGate.require_pass),
        )
        for name, evaluate in gates:
            try:
                evaluate(run, check)
            except ValueError:
                result = "Blocked"
                if (
                    name == "Human approval"
                    and run.state.get("human_approved") is None
                    and run.state.get("workflow_status") == "waiting_for_approval"
                ):
                    result = "Pending"
            else:
                result = "Passed"

            lines.append(f"| {name} | {result} |")

        return "\n".join(lines)

    def publish(self, run: BoundWorkflowRun, check: FoundryCheckRun) -> int:
        binding = run.binding
        requirement = run.state.get("requirement")

        if (
            check.binding != binding
            or requirement is None
            or requirement.request_id != binding.request_id
        ):
            raise ValueError("PR report run identity mismatch.")

        if binding.event_name != "pull_request" or binding.pull_request_number is None:
            raise ValueError("PR report requires a bound pull request number.")

        body = self._report_body(run, check)
        repo = self.client.get_repo(binding.repository_id)
        pr = repo.get_pull(binding.pull_request_number)

        if pr.base.ref != binding.base_branch or pr.head.sha != binding.commit_sha:
            raise ValueError("Pull request target or head changed after dispatch.")

        return pr.create_issue_comment(body).id