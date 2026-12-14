import asyncio
import pytest

from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.core.config import (
    OrchestratorConfig,
    ExecutionPolicy
)
from foundry.core.orchestrator import FoundryOrchestrator

from foundry.graph.execution_graph import FoundryExecutionGraph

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
            error_message="Execution failed" if failed else None,
            execution_time_ms=0
        )


@pytest.fixture
def orchestrator():

    registry = AgentRegistry()
    registry.register(MockAgent())

    config = OrchestratorConfig(
        default_policy=ExecutionPolicy(
            max_retries=0,
            retry_delay_seconds=0
        )
    )

    return FoundryOrchestrator(registry, config)


@pytest.fixture
def graph(orchestrator):

    return FoundryExecutionGraph(orchestrator).build()


def create_task(fail=False, dependencies=None):

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={"fail": fail},
        dependencies=dependencies or []
    )


def create_state(orchestrator, *tasks):

    state = orchestrator.initialize(
        RequirementInput(
            description="Build a secure authentication system",
            acceptance_criteria=["Authentication works"]
        )
    )

    return orchestrator.submit_tasks(state, list(tasks))


def test_successful_execution(graph, orchestrator):

    task = create_task()

    state = create_state(orchestrator, task)

    result = asyncio.run(graph.ainvoke(state))

    assert result["tasks"][
        str(task.task_id)
    ].status == TaskStatus.COMPLETED

    assert len(result["agent_results"]) == 1


def test_failed_execution(graph, orchestrator):

    task = create_task(fail=True)

    state = create_state(orchestrator, task)

    result = asyncio.run(graph.ainvoke(state))

    assert result["workflow_status"] == "failed"

    assert result["tasks"][
        str(task.task_id)
    ].status == TaskStatus.FAILED


def test_dependency_execution(graph, orchestrator):

    parent = create_task()

    child = create_task(
        dependencies=[parent.task_id]
    )

    state = create_state(
        orchestrator, parent, child
    )

    result = asyncio.run(graph.ainvoke(state))

    assert len(result["agent_results"]) == 2

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in result["tasks"].values()
    )


def test_original_state_unchanged(graph, orchestrator):

    task = create_task()

    state = create_state(orchestrator, task)

    asyncio.run(graph.ainvoke(state))

    assert state["tasks"][
        str(task.task_id)
    ].status == TaskStatus.PENDING

    assert state["agent_results"] == {}


def test_error_reducer_no_duplication(graph, orchestrator):

    state = create_state(
        orchestrator,
        create_task(fail=True)
    )

    state["errors"] = ["Previous warning"]

    result = asyncio.run(graph.ainvoke(state))

    assert result["errors"].count("Previous warning") == 1

    assert "Task execution failed" in result["errors"]


def test_empty_execution(graph, orchestrator):

    state = create_state(orchestrator)

    result = asyncio.run(graph.ainvoke(state))

    assert result["tasks"] == {}
    assert result["agent_results"] == {}
    assert result["workflow_status"] == "running"