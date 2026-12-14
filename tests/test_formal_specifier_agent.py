import asyncio
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)


def test_formal_specifier_execution():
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
                expression="(>= account_balance 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["account_balance"]
            )
        ]
    )

    model = MagicMock(spec=BaseChatModel)

    structured_model = model.with_structured_output.return_value

    structured_model.ainvoke = AsyncMock(
        return_value=draft
    )

    agent = FormalSpecifierAgent(model)

    task = AgentTask(
        assigned_to=AgentRole.FORMAL_SPECIFIER,
        description="Generate formal mathematical specifications.",
        input_data={
            "requirement": requirement.model_dump(mode="json"),
            "architecture": architecture.model_dump(mode="json")
        }
    )

    result = asyncio.run(agent.execute(task))

    specification = FormalSpecification.model_validate(
        result.output_data["formal_specification"]
    )

    assert result.status == AgentResultStatus.SUCCESS
    assert result.agent == AgentRole.FORMAL_SPECIFIER
    assert result.task_id == task.task_id
    assert specification.task_id == task.task_id
    assert specification.solver == "z3"
    assert specification.logic_theory == "QF_LIA"
    assert specification.constraints == draft.constraints
    assert result.execution_time_ms >= 0

    model.with_structured_output.assert_called_once_with(
        FormalSpecificationDraft
    )

    structured_model.ainvoke.assert_awaited_once()