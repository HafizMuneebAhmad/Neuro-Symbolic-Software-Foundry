import asyncio
import json
from collections import defaultdict
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.config import OrchestratorConfig, ExecutionPolicy
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.graph.state_validator import FoundryStateValidator
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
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


def create_context(responses, max_retries=1):

    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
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
                name="transactions",
                purpose="Process secure banking transactions.",
                files=["transactions.py"],
                dependencies=["accounts"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )

    specification = FormalSpecificationDraft(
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

    attempts = defaultdict(int)

    async def generate_module(messages):
        payload = json.loads(messages[1].content)

        module_name = payload["module"]["name"]
        attempt = attempts[module_name]

        attempts[module_name] += 1

        response = responses[module_name][attempt]

        if isinstance(response, Exception):
            raise response

        return ModuleCodeDraft(
            files=[
                GeneratedFile(
                    file_path=f"{module_name}.py",
                    content=response
                )
            ]
        )

    coder_model = MagicMock(spec=BaseChatModel)

    coder_model.with_structured_output.return_value.ainvoke = (
        AsyncMock(side_effect=generate_module)
    )

    registry = AgentRegistry()

    registry.register(
        ArchitectAgent(create_model(architecture))
    )

    registry.register(
        FormalSpecifierAgent(create_model(specification))
    )

    registry.register(CoderAgent(coder_model))

    config = OrchestratorConfig(
        agent_policies={
            AgentRole.CODER: ExecutionPolicy(
                max_retries=max_retries,
                retry_delay_seconds=0
            )
        }
    )

    orchestrator = FoundryOrchestrator(registry, config)

    async def prepare():
        state = orchestrator.initialize(requirement)
        state = await orchestrator.run_architecture(state)

        return await orchestrator.run_formal_specification(state)

    state = asyncio.run(prepare())

    return orchestrator, state, attempts


ACCOUNTS_SOURCE = (
    "class AccountManager:\n"
    "    def __init__(self, balance):\n"
    "        if balance < 0:\n"
    "            raise ValueError('Invalid balance')\n"
    "        self.balance = balance\n"
)

TRANSACTIONS_SOURCE = (
    "from accounts import AccountManager\n"
    "\n"
    "class TransactionManager:\n"
    "    def withdraw(self, account, amount):\n"
    "        if amount <= 0 or amount > account.balance:\n"
    "            raise ValueError('Invalid amount')\n"
    "        account.balance -= amount\n"
    "        return account.balance\n"
)


def get_coder_tasks(state):
    return {
        task.input_data["module_name"]: task
        for task in state["tasks"].values()
        if task.assigned_to == AgentRole.CODER
    }


def get_task_results(state, task):
    return [
        result
        for result in state["agent_results"].values()
        if result.task_id == task.task_id
    ]


def test_transient_model_failure_recovery():
    orchestrator, state, attempts = create_context({
        "accounts": [
            RuntimeError("Temporary model failure"),
            ACCOUNTS_SOURCE
        ],
        "transactions": [TRANSACTIONS_SOURCE]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    FoundryStateValidator.validate(updated)

    tasks = get_coder_tasks(updated)

    assert attempts["accounts"] == 2
    assert attempts["transactions"] == 1

    assert tasks["accounts"].retry_count == 1
    assert tasks["transactions"].retry_count == 0

    assert tasks["accounts"].status == TaskStatus.COMPLETED
    assert tasks["transactions"].status == TaskStatus.COMPLETED

    assert updated["current_stage"] == WorkflowStage.VERIFICATION
    assert updated["workflow_status"] == WorkflowStatus.RUNNING


def test_invalid_syntax_recovery():
    orchestrator, state, attempts = create_context({
        "accounts": [
            "class AccountManager",
            ACCOUNTS_SOURCE
        ],
        "transactions": [TRANSACTIONS_SOURCE]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    task = get_coder_tasks(updated)["accounts"]
    results = get_task_results(updated, task)

    failures = [
        result for result in results
        if result.status == AgentResultStatus.FAILURE
    ]

    successes = [
        result for result in results
        if result.status == AgentResultStatus.SUCCESS
    ]

    assert attempts["accounts"] == 2
    assert len(failures) == 1
    assert len(successes) == 1

    assert "Invalid Python syntax" in failures[0].error_message

    assert task.retry_count == 1
    assert task.status == TaskStatus.COMPLETED

    assert CodeArtifactCollector.build(updated)["accounts.py"] == (
        ACCOUNTS_SOURCE
    )


def test_missing_interface_recovery():
    orchestrator, state, attempts = create_context({
        "accounts": [
            "class InvalidManager:\n    pass\n",
            ACCOUNTS_SOURCE
        ],
        "transactions": [TRANSACTIONS_SOURCE]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    task = get_coder_tasks(updated)["accounts"]

    failures = [
        result
        for result in get_task_results(updated, task)
        if result.status == AgentResultStatus.FAILURE
    ]

    assert attempts["accounts"] == 2
    assert len(failures) == 1

    assert "Missing public interfaces" in failures[0].error_message

    assert updated["current_stage"] == WorkflowStage.VERIFICATION


def test_retry_exhaustion_stops_dependent_modules():
    orchestrator, state, attempts = create_context({
        "accounts": [
            RuntimeError("Persistent model failure"),
            RuntimeError("Persistent model failure")
        ],
        "transactions": [TRANSACTIONS_SOURCE]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    FoundryStateValidator.validate(updated)

    tasks = get_coder_tasks(updated)

    assert attempts["accounts"] == 2
    assert attempts["transactions"] == 0

    assert tasks["accounts"].status == TaskStatus.FAILED
    assert tasks["accounts"].retry_count == 1

    assert "transactions" not in tasks

    assert updated["workflow_status"] == WorkflowStatus.FAILED
    assert updated["current_stage"] == WorkflowStage.CODING

    results = get_task_results(updated, tasks["accounts"])

    assert len(results) == 2

    assert all(
        result.status == AgentResultStatus.FAILURE
        for result in results
    )


def test_dependent_module_retry():
    orchestrator, state, attempts = create_context({
        "accounts": [ACCOUNTS_SOURCE],
        "transactions": [
            RuntimeError("Temporary generation failure"),
            TRANSACTIONS_SOURCE
        ]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    tasks = get_coder_tasks(updated)

    assert attempts["accounts"] == 1
    assert attempts["transactions"] == 2

    assert tasks["accounts"].retry_count == 0
    assert tasks["transactions"].retry_count == 1

    assert updated["current_stage"] == WorkflowStage.VERIFICATION

    assert CodeArtifactCollector.build(updated) == {
        "accounts.py": ACCOUNTS_SOURCE,
        "transactions.py": TRANSACTIONS_SOURCE
    }


def test_disabled_retries():
    orchestrator, state, attempts = create_context(
        responses={
            "accounts": [
                RuntimeError("Generation failure")
            ],
            "transactions": [TRANSACTIONS_SOURCE]
        },
        max_retries=0
    )

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    task = get_coder_tasks(updated)["accounts"]

    assert attempts["accounts"] == 1
    assert attempts["transactions"] == 0

    assert task.retry_count == 0
    assert task.status == TaskStatus.FAILED

    assert updated["workflow_status"] == WorkflowStatus.FAILED


def test_failure_preserves_previous_state():
    orchestrator, state, _ = create_context({
        "accounts": [
            RuntimeError("Generation failure"),
            RuntimeError("Generation failure")
        ],
        "transactions": [TRANSACTIONS_SOURCE]
    })

    updated = asyncio.run(
        orchestrator.run_coding(state)
    )

    assert updated is not state

    assert state["workflow_status"] == WorkflowStatus.RUNNING
    assert state["current_stage"] == WorkflowStage.CODING

    assert len(state["tasks"]) == 2
    assert len(state["agent_results"]) == 2

    assert updated["architecture"] == state["architecture"]

    assert updated["formal_specification"] == (
        state["formal_specification"]
    )