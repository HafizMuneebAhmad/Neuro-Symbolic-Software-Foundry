import asyncio
from typing import Awaitable, Callable

from foundry.core.config import ExecutionPolicy

from foundry.schemas.agent_task import AgentTask
from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


class RetryManager:

    def __init__(self, policy: ExecutionPolicy):

        self.policy = policy

    def should_retry(
        self,
        task: AgentTask,
        result: AgentResult
    ) -> bool:

        return (
            result.status == AgentResultStatus.FAILURE
            and task.retry_count < self.policy.max_retries
        )

    async def execute(
        self,
        task: AgentTask,
        operation: Callable[
            [AgentTask], Awaitable[AgentResult]
        ]
    ) -> tuple[AgentTask, list[AgentResult]]:

        current_task = task.model_copy(deep=True)

        results: list[AgentResult] = []

        while True:

            result = await operation(current_task)

            results.append(result)

            if not self.should_retry(current_task, result):
                return current_task, results

            current_task.retry_count += 1

            delay = self.policy.calculate_retry_delay(
                current_task.retry_count
            )

            await asyncio.sleep(delay)
            