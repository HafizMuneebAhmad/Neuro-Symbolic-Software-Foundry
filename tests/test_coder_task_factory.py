from uuid import uuid4

import pytest

from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)
from foundry.agents.coder_task_factory import CoderTaskFactory
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.code_artifact import (
    GeneratedFile,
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

    architect_task = ArchitectTaskFactory.create(requirement)
    architect_task.status = TaskStatus.COMPLETED

    specifier_task = FormalSpecifierTaskFactory.create(
        requirement,
        architecture,
        architect_task
    )

    specifier_task.status = TaskStatus.COMPLETED

    specification = FormalSpecification(
        task_id=specifier_task.task_id,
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

    return requirement, architecture, specification, specifier_task


@pytest.fixture
def dependency_artifact():
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="accounts",
        files=[
            GeneratedFile(
                file_path="accounts.py",
                content="class AccountManager:\n    pass\n"
            )
        ]
    )


def test_root_module_task(context):
    task = CoderTaskFactory.create(
        *context,
        module_name="accounts",
        dependency_artifacts=[]
    )

    assert task.assigned_to == AgentRole.CODER
    assert task.status == TaskStatus.PENDING
    assert task.dependencies == [context[3].task_id]
    assert task.input_data["dependency_artifacts"] == []


def test_dependent_module_task(context, dependency_artifact):
    task = CoderTaskFactory.create(
        *context,
        module_name="transactions",
        dependency_artifacts=[dependency_artifact]
    )

    assert task.dependencies == [
        context[3].task_id,
        dependency_artifact.task_id
    ]

    assert ModuleCodeArtifact.model_validate(
        task.input_data["dependency_artifacts"][0]
    ) == dependency_artifact


def test_missing_dependency(context):
    with pytest.raises(ValueError, match="Dependency artifacts mismatch"):
        CoderTaskFactory.create(
            *context,
            module_name="transactions",
            dependency_artifacts=[]
        )


def test_duplicate_dependencies(context, dependency_artifact):
    with pytest.raises(ValueError, match="Duplicate dependency artifacts"):
        CoderTaskFactory.create(
            *context,
            module_name="transactions",
            dependency_artifacts=[
                dependency_artifact,
                dependency_artifact
            ]
        )


def test_incomplete_specifier_task(context):
    context[3].status = TaskStatus.RUNNING

    with pytest.raises(ValueError, match="not completed"):
        CoderTaskFactory.create(
            *context,
            module_name="accounts",
            dependency_artifacts=[]
        )


def test_specification_mismatch(context):
    context[2].task_id = uuid4()

    with pytest.raises(ValueError, match="Specification task ID mismatch"):
        CoderTaskFactory.create(
            *context,
            module_name="accounts",
            dependency_artifacts=[]
        )


def test_unknown_module(context):
    with pytest.raises(ValueError, match="Unknown module"):
        CoderTaskFactory.create(
            *context,
            module_name="unknown",
            dependency_artifacts=[]
        )