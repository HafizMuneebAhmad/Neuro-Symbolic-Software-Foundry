from uuid import uuid4
import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest

from langchain_core.language_models import BaseChatModel

from foundry.agents.coder_agent import CoderAgent
from foundry.agents.coder_output_validator import (
    CoderOutputValidator
)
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
def module():
    return ModuleSpec(
        name="accounts",
        purpose="Manage customer accounts and balances.",
        files=["accounts.py"],
        public_interfaces=[
            "AccountManager",
            "AccountManager.withdraw"
        ]
    )


@pytest.fixture
def artifact():
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="accounts",
        files=[
            GeneratedFile(
                file_path="accounts.py",
                content=(
                    "class AccountManager:\n"
                    "    def withdraw(self, amount):\n"
                    "        return amount\n"
                )
            )
        ]
    )


def test_valid_output(module, artifact):
    analysis = CoderOutputValidator.validate(
        module, artifact, "python"
    )

    assert analysis == {
        "accounts.py": [
            "AccountManager",
            "AccountManager.withdraw"
        ]
    }


def test_invalid_file_ownership(module, artifact):
    artifact.files[0].file_path = "transactions.py"

    with pytest.raises(ValueError, match="Unexpected generated files"):
        CoderOutputValidator.validate(
            module, artifact, "python"
        )


def test_invalid_path(module, artifact):
    artifact.files[0].file_path = "../accounts.py"

    with pytest.raises(ValueError, match="Invalid file path"):
        CoderOutputValidator.validate(
            module, artifact, "python"
        )


def test_invalid_syntax(module, artifact):
    artifact.files[0].content = "class AccountManager"

    with pytest.raises(ValueError, match="Invalid Python syntax"):
        CoderOutputValidator.validate(
            module, artifact, "python"
        )


def test_missing_interface(module, artifact):
    artifact.files[0].content = (
        "class AccountManager:\n"
        "    pass\n"
    )

    with pytest.raises(ValueError, match="Missing public interfaces"):
        CoderOutputValidator.validate(
            module, artifact, "python"
        )


def test_unsupported_language(module, artifact):
    with pytest.raises(ValueError, match="Unsupported validation language"):
        CoderOutputValidator.validate(
            module, artifact, "javascript"
        )


def test_language_normalization(module, artifact):
    assert CoderOutputValidator.validate(
        module, artifact, "Python"
    ) == CoderOutputValidator.validate(
        module, artifact, "python"
    )


def test_output_immutability(module, artifact):
    original_module = module.model_copy(deep=True)
    original_artifact = artifact.model_copy(deep=True)

    CoderOutputValidator.validate(
        module, artifact, "python"
    )

    assert module == original_module
    assert artifact == original_artifact


def create_task(module):
    requirement = RequirementInput(
        description="Develop a secure banking account system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A modular banking account management system.",
        modules=[module],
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

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement the accounts software module.",
        input_data={
            "requirement": requirement.model_dump(mode="json"),
            "architecture": architecture.model_dump(mode="json"),
            "formal_specification": specification.model_dump(mode="json"),
            "module_name": module.name,
            "dependency_artifacts": []
        }
    )


def create_agent(artifact):
    model = MagicMock(spec=BaseChatModel)

    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=ModuleCodeDraft(files=artifact.files)
    )

    return CoderAgent(model)


def test_coder_validated_output(module, artifact):
    agent = create_agent(artifact)
    task = create_task(module)

    result = asyncio.run(agent.execute(task))

    assert result.status == AgentResultStatus.SUCCESS

    assert result.output_data["interface_analysis"] == {
        "accounts.py": [
            "AccountManager",
            "AccountManager.withdraw"
        ]
    }

    generated = ModuleCodeArtifact.model_validate(
        result.output_data["code_artifact"]
    )

    assert generated.task_id == task.task_id
    assert generated.module_name == module.name
    assert generated.files == artifact.files


def test_coder_rejects_invalid_output(module, artifact):
    artifact.files[0].content = (
        "class IncorrectManager:\n"
        "    pass\n"
    )

    agent = create_agent(artifact)
    task = create_task(module)

    with pytest.raises(ValueError, match="Missing public interfaces"):
        asyncio.run(agent.execute(task))