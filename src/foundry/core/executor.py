import asyncio
from time import perf_counter

from foundry.agents.registry import AgentRegistry
from foundry.core.config import OrchestratorConfig
from foundry.core.scheduler import TaskScheduler
from foundry.core.router import AgentRouter
from foundry.core.retry import RetryManager
from foundry.core.infrastructure_errors import InfrastructureUnavailable, is_infrastructure_error

from foundry.graph.state import FoundryState
from foundry.graph.state_manager import FoundryStateManager
from foundry.graph.state_transaction import StateTransaction

from foundry.schemas.agent_task import AgentTask, TaskStatus
from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


class TaskExecutor:

    def __init__(
        self,
        registry: AgentRegistry,
        config: OrchestratorConfig
    ):

        self.registry = registry
        self.config = config
        self.scheduler = TaskScheduler(config)
        self.state_manager = FoundryStateManager()
        self.router = AgentRouter(registry)
    
    async def execute_with_retry(
        self,
        task: AgentTask
    ) -> tuple[AgentTask, list[AgentResult]]:

        policy = self.config.get_agent_policy(
            task.assigned_to
        )

        retry_manager = RetryManager(policy)

        return await retry_manager.execute(
            task,
            self.execute_task
        )    

    async def execute_task(
        self,
        task: AgentTask
    ) -> AgentResult:

        started = perf_counter()

        try:

            if task.status != TaskStatus.RUNNING:
                raise ValueError("Task must be running")

            agent = self.router.route_task(task)

            policy = self.config.get_agent_policy(
                task.assigned_to
            )

            result = await asyncio.wait_for(
                agent.execute(task.model_copy(deep=True)),
                timeout=policy.timeout_seconds
            )

            self.validate_result(task, result)

            result.execution_time_ms = (
                perf_counter() - started
            ) * 1000

            return result

        except TimeoutError:
            raise InfrastructureUnavailable('Agent timed out. Resume from the saved checkpoint.') from None

        except Exception as exc:

            if is_infrastructure_error(exc):
                raise InfrastructureUnavailable('Agent infrastructure is unavailable. Resume from the saved checkpoint.') from None

            return self.create_failure_result(
                task,
                str(exc) or type(exc).__name__,
                started
            )

    @staticmethod
    def validate_result(
        task: AgentTask,
        result: AgentResult
    ) -> None:

        if not isinstance(result, AgentResult):
            raise TypeError("Invalid agent result type")

        if result.task_id != task.task_id:
            raise ValueError("Result task ID mismatch")

        if result.agent != task.assigned_to:
            raise ValueError("Result agent mismatch")

        if result.status == AgentResultStatus.PARTIAL:
            raise ValueError(
                "Partial results require a continuation policy"
            )

    @staticmethod
    def create_failure_result(
        task: AgentTask,
        message: str,
        started: float
    ) -> AgentResult:

        return AgentResult(
            task_id=task.task_id,
            agent=task.assigned_to,
            status=AgentResultStatus.FAILURE,
            error_message=message,
            execution_time_ms=(
                perf_counter() - started
            ) * 1000
        )

    async def execute_batch(
        self,
        state: FoundryState
    ) -> FoundryState:

        scheduled = self.scheduler.schedule(state)

        if not scheduled:
            return state

        running_tasks = [
            task.model_copy(
                deep=True,
                update={"status": TaskStatus.RUNNING.value}
            )
            for task in scheduled
        ]

        state = StateTransaction.apply_batch(
            state,
            [
                self.state_manager.update_task(state, task)
                for task in running_tasks
            ]
        )

        executions = await asyncio.gather(
            *[
                self.execute_with_retry(task)
                for task in running_tasks
            ],
            return_exceptions=True,
        )

        for execution in executions:
            if isinstance(execution, BaseException):
                raise execution

        updates = []

        for task, results in executions:

            final_result = results[-1]

            update = self.state_manager.synchronize_task_result(
                state,
                final_result
            )

            task_key = str(task.task_id)

            update["tasks"][task_key].retry_count = (
                task.retry_count
            )

            update["agent_results"] = {
                str(result.result_id): result
                for result in results
            }

            updates.append(update)

        return StateTransaction.apply_batch(
            state,
            updates
        )
