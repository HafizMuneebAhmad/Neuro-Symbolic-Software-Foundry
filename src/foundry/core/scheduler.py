from foundry.core.config import OrchestratorConfig
from foundry.graph.state import FoundryState
from foundry.graph.state_validator import FoundryStateValidator

from foundry.schemas.agent_task import AgentTask, TaskStatus

class TaskScheduler:

    def __init__(self, config: OrchestratorConfig):

        self.config = config

    @staticmethod
    def dependencies_satisfied(
        task: AgentTask,
        tasks: dict[str, AgentTask]
    ) -> bool:

        return all(
            str(dependency) in tasks
            and tasks[str(dependency)].status == TaskStatus.COMPLETED
            for dependency in task.dependencies
        )

    def get_ready_tasks(
        self,
        state: FoundryState
    ) -> list[AgentTask]:

        tasks = state.get("tasks", {})

        ready_tasks = [
            task
            for task in tasks.values()
            if task.status == TaskStatus.PENDING
            and self.dependencies_satisfied(task, tasks)
        ]

        return sorted(
            ready_tasks,
            key=lambda task: (task.created_at, str(task.task_id))
        )

    @staticmethod
    def get_running_tasks(
        state: FoundryState
    ) -> list[AgentTask]:

        return [
            task
            for task in state.get("tasks", {}).values()
            if task.status == TaskStatus.RUNNING
        ]

    def get_available_slots(
        self,
        state: FoundryState
    ) -> int:

        running_count = len(self.get_running_tasks(state))

        return max(
            0,
            self.config.max_concurrent_agents - running_count
        )

    def schedule(
        self,
        state: FoundryState
    ) -> list[AgentTask]:

        FoundryStateValidator.validate_tasks(state)

        available_slots = self.get_available_slots(state)

        ready_tasks = self.get_ready_tasks(state)

        return ready_tasks[:available_slots]