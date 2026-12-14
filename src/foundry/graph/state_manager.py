from copy import deepcopy
from typing import Any

from foundry.graph.state import FoundryState
from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus,
    StateTransitionManager
)

from foundry.schemas.agent_task import (
    AgentTask,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)

class FoundryStateManager:
    
    @staticmethod
    def update_task(
        state: FoundryState,
        task: AgentTask
    ) -> dict[str, Any]:

        return {
            "tasks": {
                str(task.task_id): deepcopy(task)
            }
        }
        
    @staticmethod
    def update_agent_result(
        state: FoundryState,
        result: AgentResult
    ) -> dict[str, Any]:

        return {
            "agent_results": {
                str(result.result_id): deepcopy(result)
            }
        }    

    @staticmethod
    def synchronize_task_result(
        state: FoundryState,
        result: AgentResult
    ) -> dict[str, Any]:

        tasks = deepcopy(state.get("tasks", {}))

        task_key = str(result.task_id)

        if task_key not in tasks:
            raise ValueError("Referenced task does not exist")

        task = tasks[task_key]

        if task.assigned_to != result.agent:
            raise ValueError(
                "Result agent does not match assigned agent"
            )

        if task.status != TaskStatus.RUNNING:
            raise ValueError(
                "Only running tasks can receive execution results"
            )

        if result.status == AgentResultStatus.SUCCESS:
            task.status = TaskStatus.COMPLETED

        elif result.status == AgentResultStatus.FAILURE:
            task.status = TaskStatus.FAILED

        tasks[task_key] = task

        return {
        "tasks": {
            task_key: task
        },
        "agent_results": {
            str(result.result_id): deepcopy(result)
            }
        }

    @staticmethod
    def transition_stage(
        state: FoundryState,
        target: WorkflowStage
    ) -> dict[str, Any]:

        current = WorkflowStage(
            state["current_stage"]
        )

        StateTransitionManager.validate_stage_transition(
            current,
            target
        )

        return {
            "current_stage": target.value
        }

    @staticmethod
    def transition_status(
        state: FoundryState,
        target: WorkflowStatus
    ) -> dict[str, Any]:

        current = WorkflowStatus(
            state["workflow_status"]
        )

        StateTransitionManager.validate_status_transition(
            current,
            target
        )

        return {
            "workflow_status": target.value
        }