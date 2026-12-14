import asyncio
import json
from uuid import uuid4
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.coder_agent import CoderAgent
from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeDraft,
    ModuleCodeArtifact
)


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

    specification = FormalSpecification(
        task_id=uuid4(),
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

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement the accounts module.",
        input_data={
            "requirement": requirement.model_dump(mode="json"),
            "architecture": architecture.model_dump(mode="json"),
            "formal_specification": specification.model_dump(mode="json"),
            "module_name": "accounts",
            "dependency_artifacts": []
        }
    )

    draft = ModuleCodeDraft(
        files=[
            GeneratedFile(
                file_path="accounts.py",
                content=(
                    "class AccountManager:\n"
                    "    def __init__(self, balance: int):\n"
                    "        if balance < 0:\n"
                    "            raise ValueError('Invalid balance')\n"
                    "        self.balance = balance\n"
                )
            )
        ]
    )

    model = MagicMock(spec=BaseChatModel)

    invoke = AsyncMock(return_value=draft)

    model.with_structured_output.return_value.ainvoke = invoke

    return CoderAgent(model), task, draft, invoke


def test_coder_execution(context):
    agent, task, draft, invoke = context

    result = asyncio.run(agent.execute(task))

    artifact = ModuleCodeArtifact.model_validate(
        result.output_data["code_artifact"]
    )

    assert result.status == AgentResultStatus.SUCCESS
    assert result.agent == AgentRole.CODER
    assert artifact.task_id == task.task_id
    assert artifact.module_name == "accounts"
    assert artifact.files == draft.files

    invoke.assert_awaited_once()


def test_module_payload(context):
    agent, task, _, invoke = context

    asyncio.run(agent.execute(task))

    messages = invoke.await_args.args[0]
    payload = json.loads(messages[1].content)

    assert payload["module"]["name"] == "accounts"
    assert payload["dependency_artifacts"] == []

    assert payload["formal_specification"] == (
        task.input_data["formal_specification"]
    )


def test_unknown_module(context):
    agent, task, _, invoke = context

    task.input_data["module_name"] = "unknown"

    with pytest.raises(ValueError, match="Unknown module"):
        asyncio.run(agent.execute(task))

    invoke.assert_not_awaited()