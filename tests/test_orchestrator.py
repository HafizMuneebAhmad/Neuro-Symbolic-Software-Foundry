import asyncio
import pytest

from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.config import (
    OrchestratorConfig,
    ExecutionPolicy
)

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

    @property
    def role(self):

        return AgentRole.CODER

    async def execute(self, task):

        self.validate_task(task)

        failed = task.input_data.get("fail", False)

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=(
                AgentResultStatus.FAILURE
                if failed
                else AgentResultStatus.SUCCESS
            ),
            error_message=(
                "Execution failed" if failed else None
            ),
            execution_time_ms=0
        )


def create_orchestrator(
    max_iterations=10,
    fail_fast=True
):

    registry = AgentRegistry()

    registry.register(MockAgent())

    config = OrchestratorConfig(
        max_workflow_iterations=max_iterations,
        fail_fast=fail_fast,
        default_policy=ExecutionPolicy(
            max_retries=0,
            retry_delay_seconds=0
        )
    )

    return FoundryOrchestrator(registry, config)


def create_state(orchestrator):

    requirement = RequirementInput(
        description="Build a secure authentication system",
        acceptance_criteria=["Authentication works"]
    )

    return orchestrator.initialize(requirement)


def create_task(dependencies=None, fail=False):

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={"fail": fail},
        dependencies=dependencies or []
    )
def test_workflow_initialization():

    orchestrator = create_orchestrator()

    state = create_state(orchestrator)

    assert state["workflow_status"] == "running"
    assert state["current_stage"] == "architecture"


def test_task_submission():

    orchestrator = create_orchestrator()

    state = create_state(orchestrator)

    task = create_task()

    updated = orchestrator.submit_tasks(state, [task])

    assert str(task.task_id) in updated["tasks"]
    assert state["tasks"] == {}


def test_duplicate_task_submission():

    orchestrator = create_orchestrator()

    state = create_state(orchestrator)

    task = create_task()

    with pytest.raises(ValueError, match="Duplicate task"):

        orchestrator.submit_tasks(state, [task, task])


def test_dependency_chain():

    orchestrator = create_orchestrator()

    first = create_task()

    second = create_task([first.task_id])

    third = create_task([second.task_id])

    state = orchestrator.submit_tasks(
        create_state(orchestrator),
        [first, second, third]
    )

    result = asyncio.run(
        orchestrator.run_tasks(state)
    )

    assert len(result["agent_results"]) == 3

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in result["tasks"].values()
    )


def test_failure_propagation():

    orchestrator = create_orchestrator()

    parent = create_task(fail=True)

    child = create_task([parent.task_id])

    grandchild = create_task([child.task_id])

    state = orchestrator.submit_tasks(
        create_state(orchestrator),
        [parent, child, grandchild]
    )

    result = asyncio.run(
        orchestrator.run_tasks(state)
    )

    assert result["tasks"][
        str(parent.task_id)
    ].status == TaskStatus.FAILED

    assert result["tasks"][
        str(child.task_id)
    ].status == TaskStatus.BLOCKED

    assert result["tasks"][
        str(grandchild.task_id)
    ].status == TaskStatus.BLOCKED

    assert result["workflow_status"] == "failed"


def test_iteration_limit():

    orchestrator = create_orchestrator(max_iterations=1)

    parent = create_task()

    child = create_task([parent.task_id])

    state = orchestrator.submit_tasks(
        create_state(orchestrator),
        [parent, child]
    )

    result = asyncio.run(
        orchestrator.run_tasks(state)
    )

    assert result["workflow_status"] == "failed"

    assert "Maximum workflow iterations exceeded" in result["errors"]


def test_fail_fast_disabled():

    orchestrator = create_orchestrator(fail_fast=False)

    failed = create_task(fail=True)

    independent = create_task()

    state = orchestrator.submit_tasks(
        create_state(orchestrator),
        [failed, independent]
    )

    result = asyncio.run(
        orchestrator.run_tasks(state)
    )

    assert result["tasks"][
        str(independent.task_id)
    ].status == TaskStatus.COMPLETED

    assert result["workflow_status"] == "failed"


def test_empty_execution():

    orchestrator = create_orchestrator()

    state = create_state(orchestrator)

    result = asyncio.run(
        orchestrator.run_tasks(state)
    )

    assert result == state    