import pytest

from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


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

    architect_task = ArchitectTaskFactory.create(requirement)
    architect_task.status = TaskStatus.COMPLETED

    return requirement, architecture, architect_task


def test_create_formal_specifier_task(context):
    requirement, architecture, architect_task = context

    task = FormalSpecifierTaskFactory.create(*context)

    assert task.assigned_to == AgentRole.FORMAL_SPECIFIER
    assert task.status == TaskStatus.PENDING
    assert task.dependencies == [architect_task.task_id]

    assert RequirementInput.model_validate(
        task.input_data["requirement"]
    ) == requirement

    assert ArchitectureSchema.model_validate(
        task.input_data["architecture"]
    ) == architecture


def test_incomplete_dependency(context):
    requirement, architecture, architect_task = context

    architect_task.status = TaskStatus.RUNNING

    with pytest.raises(ValueError, match="not completed"):
        FormalSpecifierTaskFactory.create(*context)


def test_invalid_dependency_role(context):
    requirement, architecture, architect_task = context

    architect_task.assigned_to = AgentRole.CODER

    with pytest.raises(ValueError, match="Invalid architect task"):
        FormalSpecifierTaskFactory.create(*context)


def test_requirement_mismatch(context):
    requirement, architecture, architect_task = context

    requirement.description = "Develop an unrelated software application."

    with pytest.raises(ValueError, match="Requirement mismatch"):
        FormalSpecifierTaskFactory.create(*context)


def test_input_isolation(context):
    requirement, architecture, architect_task = context

    task = FormalSpecifierTaskFactory.create(*context)

    task.input_data["architecture"]["modules"][0]["files"].append(
        "new_file.py"
    )

    task.input_data["requirement"]["constraints"].append(
        "New constraint"
    )

    assert architecture.modules[0].files == ["accounts.py"]
    assert requirement.constraints == []
    assert architect_task.status == TaskStatus.COMPLETED
    