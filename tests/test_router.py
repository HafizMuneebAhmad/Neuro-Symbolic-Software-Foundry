import pytest

from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.core.router import (
    AgentRouter,
    AgentRoutingError
)

from foundry.graph.workflow import WorkflowStage

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole
)


class MockAgent(BaseAgent):

    def __init__(self, role):

        self._role = role

    @property
    def role(self):

        return self._role

    async def execute(self, task):

        raise NotImplementedError


@pytest.fixture
def router():

    registry = AgentRegistry()

    for role in AgentRole:

        registry.register(MockAgent(role))

    return AgentRouter(registry)


@pytest.mark.parametrize(
    "stage, expected_role",
    [
        (
            WorkflowStage.ARCHITECTURE,
            AgentRole.ARCHITECT
        ),
        (
            WorkflowStage.FORMAL_SPECIFICATION,
            AgentRole.FORMAL_SPECIFIER
        ),
        (
            WorkflowStage.CODING,
            AgentRole.CODER
        ),
        (
            WorkflowStage.VERIFICATION,
            AgentRole.VERIFIER
        ),
        (
            WorkflowStage.SECURITY_AUDIT,
            AgentRole.SECURITY_AUDITOR
        )
    ]
)
def test_stage_role_mapping(router, stage, expected_role):

    assert router.resolve_role(stage) == expected_role


@pytest.mark.parametrize(
    "stage",
    [
        WorkflowStage.INITIALIZATION,
        WorkflowStage.HUMAN_REVIEW,
        WorkflowStage.COMPLETED
    ]
)
def test_invalid_routing_stage(router, stage):

    with pytest.raises(AgentRoutingError):

        router.resolve_role(stage)


def test_stage_routing(router):

    state = {
        "current_stage": "architecture"
    }

    agent = router.route_stage(state)

    assert agent.role == AgentRole.ARCHITECT


def test_task_routing(router):

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={}
    )

    agent = router.route_task(task)

    assert agent.role == AgentRole.CODER


def test_missing_agent():

    router = AgentRouter(AgentRegistry())

    with pytest.raises(AgentRoutingError):

        router.resolve_agent(AgentRole.VERIFIER)


def test_valid_stage_assignment(router):

    state = {
        "current_stage": "coding"
    }

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={}
    )

    router.validate_stage_assignment(state, task)


def test_invalid_stage_assignment(router):

    state = {
        "current_stage": "verification"
    }

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={}
    )

    with pytest.raises(AgentRoutingError):

        router.validate_stage_assignment(state, task)