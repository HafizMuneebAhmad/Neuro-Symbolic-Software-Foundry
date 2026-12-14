from foundry.agents.base_agent import BaseAgent
from foundry.agents.registry import AgentRegistry

from foundry.graph.state import FoundryState
from foundry.graph.workflow import WorkflowStage

from foundry.schemas.agent_task import (
    AgentRole,
    AgentTask
)


class AgentRoutingError(RuntimeError):
    pass


class AgentRouter:

    STAGE_ROLE_MAPPING = {
        WorkflowStage.ARCHITECTURE: AgentRole.ARCHITECT,
        WorkflowStage.FORMAL_SPECIFICATION: AgentRole.FORMAL_SPECIFIER,
        WorkflowStage.CODING: AgentRole.CODER,
        WorkflowStage.VERIFICATION: AgentRole.VERIFIER,
        WorkflowStage.SECURITY_AUDIT: AgentRole.SECURITY_AUDITOR
    }

    def __init__(self, registry: AgentRegistry):

        self.registry = registry

    def resolve_role(
        self,
        stage: WorkflowStage
    ) -> AgentRole:

        role = self.STAGE_ROLE_MAPPING.get(stage)

        if role is None:
            raise AgentRoutingError(
                f"No agent assigned to stage: {stage.value}"
            )

        return role

    def route_stage(
        self,
        state: FoundryState
    ) -> BaseAgent:

        stage = WorkflowStage(state["current_stage"])

        role = self.resolve_role(stage)

        return self.resolve_agent(role)

    def route_task(
        self,
        task: AgentTask
    ) -> BaseAgent:

        role = AgentRole(task.assigned_to)

        agent = self.resolve_agent(role)

        agent.validate_task(task)

        return agent

    def resolve_agent(
        self,
        role: AgentRole
    ) -> BaseAgent:

        if not self.registry.contains(role):

            raise AgentRoutingError(
                f"No registered agent for role: {role.value}"
            )

        return self.registry.get(role)

    def validate_stage_assignment(
        self,
        state: FoundryState,
        task: AgentTask
    ) -> None:

        stage = WorkflowStage(state["current_stage"])

        expected_role = self.resolve_role(stage)

        if task.assigned_to != expected_role:

            raise AgentRoutingError(
                f"Stage {stage.value} requires "
                f"{expected_role.value}, received "
                f"{task.assigned_to}"
            )