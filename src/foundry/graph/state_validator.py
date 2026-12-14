from foundry.graph.state import FoundryState

from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus
)

from foundry.schemas.agent_task import TaskStatus
from foundry.schemas.agent_result import AgentResultStatus


class FoundryStateValidator:

    @classmethod
    def validate(cls, state: FoundryState) -> None:

        cls.validate_tasks(state)
        cls.validate_results(state)
        cls.validate_verification_reports(state)
        cls.validate_workflow(state)
       
    @staticmethod
    def validate_tasks(state: FoundryState) -> None:

        tasks = state.get("tasks", {})

        for key, task in tasks.items():

            if key != str(task.task_id):
                raise ValueError("Task ID mismatch")

            for dependency in task.dependencies:

                dependency_key = str(dependency)

                if dependency_key not in tasks:
                    raise ValueError(
                        f"Missing dependency: {dependency}"
                    )

                if task.status in {
                    TaskStatus.RUNNING,
                    TaskStatus.COMPLETED
                }:

                    dependency_task = tasks[dependency_key]

                    if dependency_task.status != TaskStatus.COMPLETED:
                        raise ValueError(
                            f"Unresolved dependency: {dependency}"
                        )

        visited = set()
        active = set()

        def visit(task_id: str) -> None:

            if task_id in active:
                raise ValueError("Circular task dependency")

            if task_id in visited:
                return

            active.add(task_id)

            for dependency in tasks[task_id].dependencies:
                visit(str(dependency))

            active.remove(task_id)
            visited.add(task_id)

        for task_id in tasks:
            visit(task_id)
            
    @staticmethod
    def validate_results(state: FoundryState) -> None:

        tasks = state.get("tasks", {})
        results = state.get("agent_results", {})

        successful_tasks = set()

        for key, result in results.items():

            if key != str(result.result_id):
                raise ValueError("Result ID mismatch")

            task_key = str(result.task_id)

            if task_key not in tasks:
                raise ValueError("Orphan agent result")

            task = tasks[task_key]

            if task.assigned_to != result.agent:
                raise ValueError("Agent assignment mismatch")

            if result.status == AgentResultStatus.SUCCESS:

                if task_key in successful_tasks:
                    raise ValueError(
                        "Duplicate successful task execution"
                    )

                if task.status != TaskStatus.COMPLETED:
                    raise ValueError(
                        "Successful result requires completed task"
                    )

                successful_tasks.add(task_key)

        for task_key, task in tasks.items():

            if task.status == TaskStatus.COMPLETED:

                if task_key not in successful_tasks:
                    raise ValueError(
                        "Completed task has no successful result"
                    )
    @staticmethod
    def validate_verification_reports(
        state: FoundryState
    ) -> None:

        tasks = state.get("tasks", {})
        reports = state.get("verification_reports", {})

        for key, report in reports.items():

            if key != str(report.report_id):
                raise ValueError("Report ID mismatch")

            task_key = str(report.task_id)

            if task_key not in tasks:
                raise ValueError("Orphan verification report")

            task = tasks[task_key]

            if task.assigned_to != "verifier":
                raise ValueError(
                    "Report must reference a verification task"
                )

            if report.verifier != task.assigned_to:
                raise ValueError("Verifier assignment mismatch")

    @staticmethod
    def validate_workflow(state: FoundryState) -> None:

        stage = WorkflowStage(state["current_stage"])

        status = WorkflowStatus(state["workflow_status"])

        if state.get("retry_count", 0) < 0:
            raise ValueError("Invalid retry count")

        if not state.get("requirement"):
            raise ValueError("Missing workflow requirement")

        if status == WorkflowStatus.INITIALIZED:

            if stage != WorkflowStage.INITIALIZATION:
                raise ValueError("Invalid initialization stage")

        if status == WorkflowStatus.WAITING_FOR_APPROVAL:

            if stage != WorkflowStage.HUMAN_REVIEW:
                raise ValueError("Invalid approval stage")

        if status == WorkflowStatus.COMPLETED:

            if stage != WorkflowStage.COMPLETED:
                raise ValueError("Invalid completion stage")

            if state.get("human_approved") is not True:
                raise ValueError("Human approval required")

            if any(
                task.status != TaskStatus.COMPLETED
                for task in state.get("tasks", {}).values()
            ):
                raise ValueError("Unfinished tasks detected")

        if stage == WorkflowStage.COMPLETED:

            if status != WorkflowStatus.COMPLETED:
                raise ValueError("Invalid completion status")                                                    