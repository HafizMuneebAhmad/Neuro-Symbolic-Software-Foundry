import asyncio
import json
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.constraint_consistency import (
    ConstraintConsistencyAnalyzer
)
from foundry.agents.registry import AgentRegistry
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalConstraint,
    ConstraintType,
    FormalSpecification
)
from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)
from foundry.schemas.verification_report import SolverStatus


def test_formal_specification_end_to_end():
    requirement = RequirementInput(
        description="Develop a secure banking withdrawal system.",
        constraints=["Prevent overdraft transactions"],
        acceptance_criteria=[
            "Withdrawal amount must be positive",
            "Withdrawal amount must not exceed balance",
            "Deduct the withdrawal amount from the balance",
            "Remaining balance must be non-negative"
        ]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A secure modular banking withdrawal system.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage customer account balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            ),
            ModuleSpec(
                name="transactions",
                purpose="Process secure withdrawal transactions.",
                files=["transactions.py"],
                dependencies=["accounts"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )

    draft = FormalSpecificationDraft(
        constraints=[
            FormalConstraint(
                constraint_id="PRE-001",
                description="Withdrawal amount must be positive.",
                expression="(> amount 0)",
                constraint_type=ConstraintType.PRECONDITION,
                variables=["amount"]
            ),
            FormalConstraint(
                constraint_id="PRE-002",
                description="Account must contain sufficient balance.",
                expression="(>= balance_before amount)",
                constraint_type=ConstraintType.PRECONDITION,
                variables=["balance_before", "amount"]
            ),
            FormalConstraint(
                constraint_id="POST-001",
                description="Deduct withdrawal amount from account balance.",
                expression="(= balance_after (- balance_before amount))",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["balance_after", "balance_before", "amount"]
            ),
            FormalConstraint(
                constraint_id="INV-001",
                description="Remaining balance must be non-negative.",
                expression="(>= balance_after 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["balance_after"]
            )
        ]
    )

    architect_model = MagicMock(spec=BaseChatModel)
    specifier_model = MagicMock(spec=BaseChatModel)

    architect_invoke = AsyncMock(
        return_value=architecture.model_dump(mode="json")
    )

    specifier_invoke = AsyncMock(
        return_value=draft.model_dump(mode="json")
    )

    architect_model.with_structured_output.return_value.ainvoke = (
        architect_invoke
    )

    specifier_model.with_structured_output.return_value.ainvoke = (
        specifier_invoke
    )

    registry = AgentRegistry()

    registry.register(ArchitectAgent(architect_model))
    registry.register(FormalSpecifierAgent(specifier_model))

    orchestrator = FoundryOrchestrator(registry)

    initial_state = orchestrator.initialize(requirement)

    async def execute_pipeline():
        architecture_state = await orchestrator.run_architecture(
            initial_state
        )

        final_state = await orchestrator.run_formal_specification(
            architecture_state
        )

        return architecture_state, final_state

    architecture_state, final_state = asyncio.run(
        execute_pipeline()
    )

    FoundryStateValidator.validate(architecture_state)
    FoundryStateValidator.validate(final_state)

    assert final_state["current_stage"] == WorkflowStage.CODING
    assert final_state["workflow_status"] == WorkflowStatus.RUNNING

    assert final_state["requirement"] == requirement
    assert final_state["architecture"] == architecture

    specification = final_state["formal_specification"]

    assert isinstance(specification, FormalSpecification)
    assert len(specification.constraints) == 4
    assert specification.constraints == draft.constraints

    tasks = {
        task.assigned_to: task
        for task in final_state["tasks"].values()
    }

    architect_task = tasks[AgentRole.ARCHITECT]
    specifier_task = tasks[AgentRole.FORMAL_SPECIFIER]

    assert architect_task.status == TaskStatus.COMPLETED
    assert specifier_task.status == TaskStatus.COMPLETED

    assert specifier_task.dependencies == [architect_task.task_id]
    assert specification.task_id == specifier_task.task_id

    results = {
        result.agent: result
        for result in final_state["agent_results"].values()
    }

    specifier_result = results[AgentRole.FORMAL_SPECIFIER]

    assert specifier_result.status == AgentResultStatus.SUCCESS

    assert specifier_result.output_data["constraint_consistency"] == {
        "PRE-001": "sat",
        "PRE-002": "sat",
        "POST-001": "sat",
        "INV-001": "sat"
    }

    analyzer = ConstraintConsistencyAnalyzer()

    assert analyzer.check_group(
        specification.constraints
    ) == SolverStatus.SAT

    messages = specifier_invoke.await_args.args[0]
    payload = json.loads(messages[1].content)

    assert RequirementInput.model_validate(
        payload["requirement"]
    ) == requirement

    assert ArchitectureSchema.model_validate(
        payload["architecture"]
    ) == architecture

    architect_invoke.assert_awaited_once()
    specifier_invoke.assert_awaited_once()

    assert initial_state["tasks"] == {}
    assert initial_state["architecture"] is None
    assert architecture_state["formal_specification"] is None
    assert len(architecture_state["tasks"]) == 1
    assert len(final_state["tasks"]) == 2