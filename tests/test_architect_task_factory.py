from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput


def create_requirement() -> RequirementInput:
    return RequirementInput(
        description="Develop a secure inventory management system.",
        constraints=["Use Python"],
        acceptance_criteria=["Prevent negative stock quantities"]
    )


def test_create_architect_task():
    requirement = create_requirement()

    task = ArchitectTaskFactory.create(requirement)

    assert task.assigned_to == AgentRole.ARCHITECT
    assert task.status == TaskStatus.PENDING
    assert task.dependencies == []
    assert task.retry_count == 0

    assert RequirementInput.model_validate(
        task.input_data["requirement"]
    ) == requirement


def test_task_identity():
    requirement = create_requirement()

    first = ArchitectTaskFactory.create(requirement)
    second = ArchitectTaskFactory.create(requirement)

    assert first.task_id != second.task_id


def test_requirement_isolation():
    requirement = create_requirement()

    task = ArchitectTaskFactory.create(requirement)

    task.input_data["requirement"]["constraints"].append(
        "Additional constraint"
    )

    assert requirement.constraints == ["Use Python"]
    