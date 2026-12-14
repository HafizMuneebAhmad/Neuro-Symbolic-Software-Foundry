import asyncio
import pytest

from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


class MockAgent(BaseAgent):

    def __init__(self, role: AgentRole):
        self._role = role

    @property
    def role(self) -> AgentRole:
        return self._role

    async def execute(self, task: AgentTask) -> AgentResult:

        self.validate_task(task)

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            output_data={"executed": True},
            execution_time_ms=0
        )


@pytest.fixture
def registry():
    return AgentRegistry()


def test_agent_registration(registry):

    agent = MockAgent(AgentRole.CODER)

    registry.register(agent)

    assert len(registry) == 1
    assert registry.contains(AgentRole.CODER)


def test_agent_retrieval(registry):

    agent = MockAgent(AgentRole.ARCHITECT)

    registry.register(agent)

    assert registry.get(AgentRole.ARCHITECT) is agent


def test_duplicate_registration(registry):

    registry.register(MockAgent(AgentRole.CODER))

    with pytest.raises(ValueError):
        registry.register(MockAgent(AgentRole.CODER))


def test_unregistered_agent(registry):

    with pytest.raises(KeyError):
        registry.get(AgentRole.VERIFIER)


def test_agent_removal(registry):

    registry.register(MockAgent(AgentRole.CODER))

    registry.unregister(AgentRole.CODER)

    assert len(registry) == 0


def test_required_agents_validation(registry):

    registry.register(MockAgent(AgentRole.CODER))

    with pytest.raises(ValueError):
        registry.validate_required_agents({
            AgentRole.CODER,
            AgentRole.VERIFIER
        })


def test_invalid_agent_registration(registry):

    with pytest.raises(TypeError):
        registry.register(object())


def test_agent_execution():

    agent = MockAgent(AgentRole.CODER)

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={}
    )

    result = asyncio.run(agent.execute(task))

    assert result.status == AgentResultStatus.SUCCESS
    assert result.task_id == task.task_id
    assert result.output_data["executed"] is True


def test_agent_task_mismatch():

    agent = MockAgent(AgentRole.CODER)

    task = AgentTask(
        assigned_to=AgentRole.VERIFIER,
        description="Verify authentication module",
        input_data={}
    )

    with pytest.raises(ValueError):
        asyncio.run(agent.execute(task))


def test_abstract_agent_instantiation():

    with pytest.raises(TypeError):
        BaseAgent()