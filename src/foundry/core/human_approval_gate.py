from foundry.core.github_check_runs import FoundryCheckRun
from foundry.schemas.github_run import BoundWorkflowRun


class HumanApprovalGateError(ValueError):
    pass


class HumanApprovalGate:
    @staticmethod
    def require_pass(run: BoundWorkflowRun, check: FoundryCheckRun) -> None:
        state = run.state
        requirement = state.get("requirement")

        if (
            check.binding != run.binding
            or requirement is None
            or requirement.request_id != run.binding.request_id
        ):
            raise HumanApprovalGateError("Human approval run identity mismatch.")

        if state.get("human_approved") is not True:
            raise HumanApprovalGateError("Explicit human approval is required.")

        if (
            state.get("current_stage") != "completed"
            or state.get("workflow_status") != "completed"
        ):
            raise HumanApprovalGateError("Approved workflow has not completed.")