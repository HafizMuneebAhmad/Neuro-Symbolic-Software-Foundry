import asyncio
import pytest

from foundry.core.retry import RetryManager
from foundry.core.config import ExecutionPolicy

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


@pytest.fixture
def task():

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={},
        status=TaskStatus.RUNNING
    )


@pytest.fixture
def manager():

    return RetryManager(
        ExecutionPolicy(
            max_retries=3,
            retry_delay_seconds=0
        )
    )


def create_result(task, success):

    return AgentResult(
        task_id=task.task_id,
        agent=task.assigned_to,
        status=(
            AgentResultStatus.SUCCESS
            if success
            else AgentResultStatus.FAILURE
        ),
        error_message=None if success else "Execution failed",
        execution_time_ms=10
    )


def test_success_without_retry(manager, task):

    async def operation(task):

        return create_result(task, True)

    updated, results = asyncio.run(
        manager.execute(task, operation)
    )

    assert updated.retry_count == 0
    assert len(results) == 1


def test_retry_until_success(manager, task):

    attempts = 0

    async def operation(task):

        nonlocal attempts

        attempts += 1

        return create_result(task, attempts == 3)

    updated, results = asyncio.run(
        manager.execute(task, operation)
    )

    assert updated.retry_count == 2
    assert len(results) == 3
    assert results[-1].status == AgentResultStatus.SUCCESS


def test_retry_limit(manager, task):

    async def operation(task):

        return create_result(task, False)

    updated, results = asyncio.run(
        manager.execute(task, operation)
    )

    assert updated.retry_count == 3
    assert len(results) == 4
    assert results[-1].status == AgentResultStatus.FAILURE


def test_zero_retries(task):

    manager = RetryManager(
        ExecutionPolicy(
            max_retries=0,
            retry_delay_seconds=0
        )
    )

    async def operation(task):

        return create_result(task, False)

    updated, results = asyncio.run(
        manager.execute(task, operation)
    )

    assert updated.retry_count == 0
    assert len(results) == 1


def test_original_task_unchanged(manager, task):

    async def operation(task):

        return create_result(task, False)

    updated, _ = asyncio.run(
        manager.execute(task, operation)
    )

    assert task.retry_count == 0
    assert updated.retry_count == 3


def test_existing_retry_count(manager, task):

    task.retry_count = 2

    async def operation(task):

        return create_result(task, False)

    updated, results = asyncio.run(
        manager.execute(task, operation)
    )

    assert updated.retry_count == 3
    assert len(results) == 2