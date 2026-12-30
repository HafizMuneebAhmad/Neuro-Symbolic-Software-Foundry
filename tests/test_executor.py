import asyncio
import pytest

from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.core.executor import TaskExecutor
from foundry.core.config import (
    OrchestratorConfig,
    ExecutionPolicy
)

from foundry.graph.state_factory import FoundryStateFactory

from foundry.schemas.requirements import RequirementInput
from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


class MockAgent(BaseAgent):

    def __init__(self, delay=0, fail=False):

        self.delay = delay
        self.fail = fail

    @property
    def role(self) -> AgentRole:

        return AgentRole.CODER

    async def execute(self, task: AgentTask) -> AgentResult:

        self.validate_task(task)

        await asyncio.sleep(self.delay)

        if self.fail:
            raise RuntimeError("Agent failed")

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            output_data={"executed": True},
            execution_time_ms=0
        )


def create_executor(delay=0, fail=False, timeout=1):

    registry = AgentRegistry()

    registry.register(
        MockAgent(delay=delay, fail=fail)
    )

    config = OrchestratorConfig(
        max_concurrent_agents=2,
        default_policy=ExecutionPolicy(
            timeout_seconds=timeout,
            retry_delay_seconds=0
        )
    )

    return TaskExecutor(registry, config)


def create_task(dependencies=None):

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={},
        dependencies=dependencies or []
    )


def create_state(*tasks):

    state = FoundryStateFactory.create_initial_state(
        RequirementInput(
            description="Build a secure authentication system",
            acceptance_criteria=["Authentication works"]
        )
    )

    state["tasks"] = {
        str(task.task_id): task
        for task in tasks
    }

    return state

def test_successful_execution():

    executor = create_executor()

    task = create_task()

    task.status = TaskStatus.RUNNING

    result = asyncio.run(
        executor.execute_task(task)
    )

    assert result.status == AgentResultStatus.SUCCESS


def test_failed_execution():

    executor = create_executor(fail=True)

    task = create_task()
    task.status = TaskStatus.RUNNING

    result = asyncio.run(
        executor.execute_task(task)
    )

    assert result.status == AgentResultStatus.FAILURE
    assert result.error_message == "Agent failed"


def test_execution_timeout():

    executor = create_executor(
        delay=1,
        timeout=0.01
    )

    task = create_task()
    task.status = TaskStatus.RUNNING

    from foundry.core.infrastructure_errors import InfrastructureUnavailable
    with pytest.raises(InfrastructureUnavailable, match='timed out'):
        asyncio.run(executor.execute_task(task))


def test_parallel_batch():

    executor = create_executor()

    state = create_state(
        create_task(),
        create_task()
    )

    updated = asyncio.run(
        executor.execute_batch(state)
    )

    assert len(updated["agent_results"]) == 2

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in updated["tasks"].values()
    )


def test_dependency_aware_execution():

    executor = create_executor()

    parent = create_task()

    child = create_task(
        dependencies=[parent.task_id]
    )

    state = create_state(parent, child)

    first = asyncio.run(
        executor.execute_batch(state)
    )

    assert first["tasks"][
        str(parent.task_id)
    ].status == TaskStatus.COMPLETED

    assert first["tasks"][
        str(child.task_id)
    ].status == TaskStatus.PENDING

    second = asyncio.run(
        executor.execute_batch(first)
    )

    assert second["tasks"][
        str(child.task_id)
    ].status == TaskStatus.COMPLETED


def test_batch_concurrency_limit():

    executor = create_executor()

    state = create_state(
        *[create_task() for _ in range(5)]
    )

    updated = asyncio.run(
        executor.execute_batch(state)
    )

    assert len(updated["agent_results"]) == 2

    assert sum(
        task.status == TaskStatus.PENDING
        for task in updated["tasks"].values()
    ) == 3


def test_failed_task_synchronization():

    executor = create_executor(fail=True)

    task = create_task()

    updated = asyncio.run(
        executor.execute_batch(create_state(task))
    )

    assert updated["tasks"][
        str(task.task_id)
    ].status == TaskStatus.FAILED


def test_original_state_unchanged():

    executor = create_executor()

    task = create_task()

    state = create_state(task)

    asyncio.run(executor.execute_batch(state))

    assert task.status == TaskStatus.PENDING
    assert state["agent_results"] == {}


def test_empty_batch():

    executor = create_executor()

    state = create_state()

    updated = asyncio.run(
        executor.execute_batch(state)
    )

    assert updated == state
