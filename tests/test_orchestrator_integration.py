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
from foundry.graph.state_validator import FoundryStateValidator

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

    def __init__(self, role: AgentRole, failures: int = 0):

        self._role = role
        self.failures = failures
        self.attempts = {}

    @property
    def role(self) -> AgentRole:

        return self._role

    async def execute(self, task: AgentTask) -> AgentResult:

        self.validate_task(task)

        key = str(task.task_id)

        self.attempts[key] = self.attempts.get(key, 0) + 1

        failed = self.attempts[key] <= self.failures

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=(
                AgentResultStatus.FAILURE
                if failed
                else AgentResultStatus.SUCCESS
            ),
            output_data={
                "agent": self.role.value,
                "attempt": self.attempts[key]
            },
            error_message="Temporary failure" if failed else None,
            execution_time_ms=0
        )


@pytest.fixture
def registry():

    registry = AgentRegistry()

    for role in AgentRole:
        registry.register(MockAgent(role))

    return registry


@pytest.fixture
def orchestrator(registry):

    config = OrchestratorConfig(
        max_concurrent_agents=3,
        max_workflow_iterations=20,
        default_policy=ExecutionPolicy(
            max_retries=2,
            retry_delay_seconds=0
        )
    )

    return FoundryOrchestrator(registry, config)


def create_task(role, dependencies=None):

    return AgentTask(
        assigned_to=role,
        description=f"Execute {role.value} responsibilities",
        input_data={},
        dependencies=dependencies or []
    )


def create_pipeline():

    tasks = []

    for role in AgentRole:

        dependencies = [tasks[-1].task_id] if tasks else []

        tasks.append(create_task(role, dependencies))

    return tasks


def execute_pipeline(orchestrator, tasks):

    requirement = RequirementInput(
        description="Build a secure modular authentication system",
        acceptance_criteria=["All components must be verified"]
    )

    state = orchestrator.initialize(requirement)

    state = orchestrator.submit_tasks(state, tasks)

    graph = FoundryExecutionGraph(orchestrator).build()

    return asyncio.run(graph.ainvoke(state))


def test_complete_pipeline(orchestrator):

    result = execute_pipeline(
        orchestrator, create_pipeline()
    )

    assert len(result["agent_results"]) == 5

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in result["tasks"].values()
    )


def test_cross_agent_execution(orchestrator):

    result = execute_pipeline(
        orchestrator, create_pipeline()
    )

    executed_roles = {
        item.agent
        for item in result["agent_results"].values()
    }

    assert executed_roles == set(AgentRole)


def test_retry_recovery(orchestrator, registry):

    registry.unregister(AgentRole.CODER)

    registry.register(
        MockAgent(AgentRole.CODER, failures=2)
    )

    task = create_task(AgentRole.CODER)

    result = execute_pipeline(orchestrator, [task])

    updated = result["tasks"][str(task.task_id)]

    assert updated.status == TaskStatus.COMPLETED
    assert updated.retry_count == 2
    assert len(result["agent_results"]) == 3


def test_retry_exhaustion(orchestrator, registry):

    registry.unregister(AgentRole.VERIFIER)

    registry.register(
        MockAgent(AgentRole.VERIFIER, failures=10)
    )

    task = create_task(AgentRole.VERIFIER)

    result = execute_pipeline(orchestrator, [task])

    updated = result["tasks"][str(task.task_id)]

    assert updated.status == TaskStatus.FAILED
    assert updated.retry_count == 2
    assert result["workflow_status"] == "failed"


def test_failure_propagation(orchestrator, registry):

    registry.unregister(AgentRole.CODER)

    registry.register(
        MockAgent(AgentRole.CODER, failures=10)
    )

    result = execute_pipeline(
        orchestrator, create_pipeline()
    )

    statuses = {
        task.assigned_to: task.status
        for task in result["tasks"].values()
    }

    assert statuses[AgentRole.ARCHITECT] == TaskStatus.COMPLETED
    assert statuses[AgentRole.FORMAL_SPECIFIER] == TaskStatus.COMPLETED
    assert statuses[AgentRole.CODER] == TaskStatus.FAILED
    assert statuses[AgentRole.VERIFIER] == TaskStatus.BLOCKED
    assert statuses[AgentRole.SECURITY_AUDITOR] == TaskStatus.BLOCKED


def test_pipeline_integrity(orchestrator):

    result = execute_pipeline(
        orchestrator, create_pipeline()
    )

    FoundryStateValidator.validate(result)


@pytest.mark.parametrize("role", list(AgentRole))
def test_agent_consistency(orchestrator, role):

    task = create_task(role)

    result = execute_pipeline(orchestrator, [task])

    agent_result = next(
        iter(result["agent_results"].values())
    )

    assert agent_result.agent == role
    assert agent_result.task_id == task.task_id