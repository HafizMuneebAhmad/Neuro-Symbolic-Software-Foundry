import asyncio
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.architecture_dependency import (
    ArchitectureDependencyAnalyzer
)
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.config import OrchestratorConfig, ExecutionPolicy
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


def test_architect_end_to_end():
    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
        target_language="python",
        constraints=[
            "Use modular architecture",
            "Prevent unauthorized transactions"
        ],
        acceptance_criteria=[
            "Prevent negative account balances",
            "Maintain transaction consistency"
        ]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A modular and secure banking transaction platform.",
        modules=[
            ModuleSpec(
                name="database",
                purpose="Manage persistent banking records.",
                files=["database.py"],
                public_interfaces=["DatabaseManager"]
            ),
            ModuleSpec(
                name="accounts",
                purpose="Manage customer accounts and balances.",
                files=["accounts.py"],
                dependencies=["database"],
                public_interfaces=["AccountManager"]
            ),
            ModuleSpec(
                name="security",
                purpose="Manage authentication and authorization.",
                files=["security.py"],
                public_interfaces=["SecurityManager"]
            ),
            ModuleSpec(
                name="transactions",
                purpose="Process secure banking transactions.",
                files=["transactions.py"],
                dependencies=["accounts", "security"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )

    invalid_architecture = architecture.model_copy(deep=True)
    invalid_architecture.modules[1].files = ["database.py"]

    model = MagicMock(spec=BaseChatModel)

    invoke = AsyncMock(
        side_effect=[
            invalid_architecture.model_dump(mode="json"),
            architecture.model_dump(mode="json")
        ]
    )

    model.with_structured_output.return_value.ainvoke = invoke

    registry = AgentRegistry()
    registry.register(ArchitectAgent(model))

    config = OrchestratorConfig(
        agent_policies={
            AgentRole.ARCHITECT: ExecutionPolicy(
                max_retries=1,
                retry_delay_seconds=0
            )
        }
    )

    orchestrator = FoundryOrchestrator(registry, config)

    initial_state = orchestrator.initialize(requirement)

    state = asyncio.run(
        orchestrator.run_architecture(initial_state)
    )

    FoundryStateValidator.validate(state)

    assert state["requirement"] == requirement
    assert state["architecture"] == architecture
    assert state["current_stage"] == WorkflowStage.FORMAL_SPECIFICATION
    assert state["workflow_status"] == WorkflowStatus.RUNNING
    assert state["formal_specification"] is None

    task = next(iter(state["tasks"].values()))

    assert task.status == TaskStatus.COMPLETED
    assert task.assigned_to == AgentRole.ARCHITECT
    assert task.retry_count == 1
    assert invoke.await_count == 2

    results = list(state["agent_results"].values())

    failures = [
        result for result in results
        if result.status == AgentResultStatus.FAILURE
    ]

    successes = [
        result for result in results
        if result.status == AgentResultStatus.SUCCESS
    ]

    assert len(failures) == 1
    assert len(successes) == 1

    assert "Duplicate file ownership" in failures[0].error_message

    success = successes[0]

    assert success.task_id == task.task_id

    assert success.output_data["execution_layers"] == [
        ["database", "security"],
        ["accounts"],
        ["transactions"]
    ]

    assert ArchitectureDependencyAnalyzer.get_transitive_dependencies(
        state["architecture"],
        "transactions"
    ) == {"accounts", "database", "security"}

    for call in invoke.await_args_list:
        messages = call.args[0]

        assert RequirementInput.model_validate_json(
            messages[1].content
        ) == requirement

    assert initial_state["architecture"] is None
    assert initial_state["tasks"] == {}
    assert initial_state["agent_results"] == {}