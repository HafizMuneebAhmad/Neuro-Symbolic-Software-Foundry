import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.graph.state_validator import FoundryStateValidator
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)


def create_model(response):
    model = MagicMock(spec=BaseChatModel)

    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=response
    )

    return model


@pytest.fixture
def context():
    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A secure banking transaction platform.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage customer accounts and balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            )
        ],
        entrypoints=["accounts"]
    )

    draft = FormalSpecificationDraft(
        constraints=[
            FormalConstraint(
                constraint_id="INV-001",
                description="Account balance must remain non-negative.",
                expression="(>= balance 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["balance"]
            )
        ]
    )

    registry = AgentRegistry()

    registry.register(
        ArchitectAgent(create_model(architecture))
    )

    registry.register(
        FormalSpecifierAgent(create_model(draft))
    )

    orchestrator = FoundryOrchestrator(registry)

    initial = orchestrator.initialize(requirement)

    state = asyncio.run(
        orchestrator.run_architecture(initial)
    )

    return orchestrator, state


def test_formal_specification_execution(context):
    orchestrator, state = context

    updated = asyncio.run(
        orchestrator.run_formal_specification(state)
    )

    FoundryStateValidator.validate(updated)

    assert updated["formal_specification"] is not None
    assert updated["current_stage"] == WorkflowStage.CODING
    assert updated["workflow_status"] == WorkflowStatus.RUNNING
    assert updated["architecture"] == state["architecture"]


def test_task_dependency(context):
    orchestrator, state = context

    updated = asyncio.run(
        orchestrator.run_formal_specification(state)
    )

    tasks = {
        task.assigned_to: task
        for task in updated["tasks"].values()
    }

    architect = tasks[AgentRole.ARCHITECT]
    specifier = tasks[AgentRole.FORMAL_SPECIFIER]

    assert specifier.dependencies == [architect.task_id]
    assert specifier.status == TaskStatus.COMPLETED

    assert updated["formal_specification"].task_id == (
        specifier.task_id
    )


def test_state_immutability(context):
    orchestrator, state = context

    updated = asyncio.run(
        orchestrator.run_formal_specification(state)
    )

    assert updated is not state
    assert state["formal_specification"] is None
    assert len(state["tasks"]) == 1
    assert len(updated["tasks"]) == 2


def test_missing_architecture(context):
    orchestrator, state = context

    state["architecture"] = None

    with pytest.raises(ValueError, match="Architecture is missing"):
        asyncio.run(
            orchestrator.run_formal_specification(state)
        )


def test_invalid_stage(context):
    orchestrator, state = context

    state["current_stage"] = WorkflowStage.CODING.value

    with pytest.raises(
        ValueError,
        match="Invalid formal specification stage"
    ):
        asyncio.run(
            orchestrator.run_formal_specification(state)
        )