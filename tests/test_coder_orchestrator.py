import asyncio
import json
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.code_artifact_collector import CodeArtifactCollector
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
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeDraft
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
        description="Develop a secure modular banking transaction system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A secure modular banking transaction platform.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage customer account balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            ),
            ModuleSpec(
                name="security",
                purpose="Manage transaction authorization.",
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

    generated_sources = {
        "accounts": (
            "class AccountManager:\n"
            "    def __init__(self, balance):\n"
            "        if balance < 0:\n"
            "            raise ValueError('Invalid balance')\n"
            "        self.balance = balance\n"
        ),
        "security": (
            "class SecurityManager:\n"
            "    def authorize(self, approved):\n"
            "        return approved is True\n"
        ),
        "transactions": (
            "from accounts import AccountManager\n"
            "from security import SecurityManager\n"
            "\n"
            "class TransactionManager:\n"
            "    def withdraw(self, account, amount, approved):\n"
            "        if not SecurityManager().authorize(approved):\n"
            "            raise PermissionError('Unauthorized')\n"
            "        if amount <= 0 or amount > account.balance:\n"
            "            raise ValueError('Invalid amount')\n"
            "        account.balance -= amount\n"
            "        return account.balance\n"
        )
    }

    execution_history = []

    async def generate_module(messages):
        payload = json.loads(messages[1].content)

        module_name = payload["module"]["name"]

        execution_history.append(payload)

        return ModuleCodeDraft(
            files=[
                GeneratedFile(
                    file_path=f"{module_name}.py",
                    content=generated_sources[module_name]
                )
            ]
        )

    coder_model = MagicMock(spec=BaseChatModel)

    invoke = AsyncMock(side_effect=generate_module)

    coder_model.with_structured_output.return_value.ainvoke = invoke

    registry = AgentRegistry()

    registry.register(
        ArchitectAgent(create_model(architecture))
    )

    registry.register(
        FormalSpecifierAgent(create_model(draft))
    )

    registry.register(
        CoderAgent(coder_model)
    )

    orchestrator = FoundryOrchestrator(registry)

    async def prepare_state():
        initial = orchestrator.initialize(requirement)

        designed = await orchestrator.run_architecture(initial)

        return await orchestrator.run_formal_specification(
            designed
        )

    state = asyncio.run(prepare_state())

    return (
        orchestrator,
        state,
        execution_history,
        generated_sources,
        invoke
    )


def test_coding_execution(context):
    orchestrator, state, _, _, invoke = context

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    FoundryStateValidator.validate(updated)

    assert updated["current_stage"] == WorkflowStage.VERIFICATION
    assert updated["workflow_status"] == WorkflowStatus.RUNNING
    assert invoke.await_count == 3

    coder_tasks = [
        task
        for task in updated["tasks"].values()
        if task.assigned_to == AgentRole.CODER
    ]

    assert len(coder_tasks) == 3

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in coder_tasks
    )


def test_layer_execution_order(context):
    orchestrator, state, history, _, _ = context

    asyncio.run(
        orchestrator.run_coding(state)
    )

    order = [
        payload["module"]["name"]
        for payload in history
    ]

    assert set(order[:2]) == {"accounts", "security"}
    assert order[2] == "transactions"


def test_dependency_context_injection(context):
    orchestrator, state, history, sources, _ = context

    asyncio.run(
        orchestrator.run_coding(state)
    )

    payloads = {
        payload["module"]["name"]: payload
        for payload in history
    }

    assert payloads["accounts"]["dependency_artifacts"] == []
    assert payloads["security"]["dependency_artifacts"] == []

    dependencies = payloads["transactions"]["dependency_artifacts"]

    assert [
        artifact["module_name"]
        for artifact in dependencies
    ] == ["accounts", "security"]

    for artifact in dependencies:

        name = artifact["module_name"]

        assert artifact["files"][0]["content"] == sources[name]


def test_task_dependency_graph(context):
    orchestrator, state, _, _, _ = context

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    specifier = next(
        task
        for task in updated["tasks"].values()
        if task.assigned_to == AgentRole.FORMAL_SPECIFIER
    )

    coder_tasks = {
        task.input_data["module_name"]: task
        for task in updated["tasks"].values()
        if task.assigned_to == AgentRole.CODER
    }

    assert coder_tasks["accounts"].dependencies == [
        specifier.task_id
    ]

    assert coder_tasks["security"].dependencies == [
        specifier.task_id
    ]

    assert coder_tasks["transactions"].dependencies == [
        specifier.task_id,
        coder_tasks["accounts"].task_id,
        coder_tasks["security"].task_id
    ]


def test_project_assembly(context):
    orchestrator, state, _, sources, _ = context

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    files = CodeArtifactCollector.build(updated)

    assert files == {
        f"{name}.py": source
        for name, source in sources.items()
    }


def test_state_immutability(context):
    orchestrator, state, _, _, _ = context

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    assert updated is not state
    assert state["current_stage"] == WorkflowStage.CODING
    assert len(state["tasks"]) == 2
    assert len(updated["tasks"]) == 5

    assert len(state["agent_results"]) == 2
    assert len(updated["agent_results"]) == 5

    assert updated["architecture"] == state["architecture"]

    assert updated["formal_specification"] == (
        state["formal_specification"]
    )


def test_missing_formal_specification(context):
    orchestrator, state, _, _, invoke = context

    state["formal_specification"] = None

    with pytest.raises(
        ValueError,
        match="Formal specification is missing"
    ):
        asyncio.run(
            orchestrator.run_coding(state)
        )

    invoke.assert_not_awaited()


def test_invalid_coding_stage(context):
    orchestrator, state, _, _, invoke = context

    state["current_stage"] = WorkflowStage.VERIFICATION.value

    with pytest.raises(ValueError, match="Invalid coding stage"):
        asyncio.run(
            orchestrator.run_coding(state)
        )

    invoke.assert_not_awaited()