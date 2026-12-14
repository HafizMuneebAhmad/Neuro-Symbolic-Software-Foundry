from copy import deepcopy

import pytest

from foundry.agents.verifier_task_factory import VerifierTaskFactory
from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)
from foundry.agents.coder_task_factory import CoderTaskFactory

from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow import WorkflowStage, WorkflowStatus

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
from foundry.schemas.agent_task import (
    AgentRole,
    AgentTask,
    TaskStatus
)
from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)


@pytest.fixture
def verification_state() -> FoundryState:

    requirement = RequirementInput(
        description="Implement a function returning a non-negative integer.",
        acceptance_criteria=[
            "Function returns a non-negative integer."
        ]
    )

    architecture = ArchitectureSchema(
        project_name="math_project",
        project_description="A mathematical utility project.",
        modules=[
            ModuleSpec(
                name="calculator",
                purpose="Provide mathematical utility functions.",
                files=["calculator.py"],
                public_interfaces=["calculate"]
            )
        ],
        entrypoints=["calculator"]
    )

    architect_task = ArchitectTaskFactory.create(requirement)
    architect_task.status = TaskStatus.COMPLETED

    formal_task = FormalSpecifierTaskFactory.create(
        requirement,
        architecture,
        architect_task
    )

    formal_task.status = TaskStatus.COMPLETED

    specification = FormalSpecification(
        task_id=formal_task.task_id,
        constraints=[
            FormalConstraint(
                constraint_id="POST_001",
                description="Output must be non-negative.",
                expression="(>= result 0)",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result"]
            )
        ]
    )

    coder_task = CoderTaskFactory.create(
        requirement=requirement,
        architecture=architecture,
        specification=specification,
        formal_specifier_task=formal_task,
        module_name="calculator",
        dependency_artifacts=[]
    )

    coder_task.status = TaskStatus.COMPLETED

    artifact = ModuleCodeArtifact(
        task_id=coder_task.task_id,
        module_name="calculator",
        files=[
            GeneratedFile(
                file_path="calculator.py",
                content="def calculate():\n    return 10\n"
            )
        ]
    )

    architect_result = AgentResult(
        task_id=architect_task.task_id,
        agent=AgentRole.ARCHITECT,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=10,
        output_data={
            "architecture": architecture.model_dump(mode="json"),
            "execution_layers": [["calculator"]]
        }
    )

    formal_result = AgentResult(
        task_id=formal_task.task_id,
        agent=AgentRole.FORMAL_SPECIFIER,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=10,
        output_data={
            "formal_specification": specification.model_dump(
                mode="json"
            ),
            "constraint_consistency": {
                "POST_001": "sat"
            }
        }
    )

    coder_result = AgentResult(
        task_id=coder_task.task_id,
        agent=AgentRole.CODER,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=10,
        output_data={
            "code_artifact": artifact.model_dump(mode="json"),
            "interface_analysis": {
                "calculator.py": ["calculate"]
            }
        }
    )

    state = FoundryStateFactory.create_initial_state(
        requirement
    )

    state.update({
        "architecture": architecture,
        "formal_specification": specification,
        "current_stage": WorkflowStage.VERIFICATION.value,
        "workflow_status": WorkflowStatus.RUNNING.value,
        "tasks": {
            str(task.task_id): task
            for task in [
                architect_task,
                formal_task,
                coder_task
            ]
        },
        "agent_results": {
            str(result.result_id): result
            for result in [
                architect_result,
                formal_result,
                coder_result
            ]
        }
    })

    return state


def test_create_verifier_task(verification_state):
    task = VerifierTaskFactory.create(verification_state)

    assert isinstance(task, AgentTask)
    assert task.assigned_to == AgentRole.VERIFIER
    assert task.status == TaskStatus.PENDING
    assert len(task.dependencies) == 2

    assert set(task.input_data) == {
        "requirement",
        "architecture",
        "formal_specification",
        "code_artifacts"
    }


def test_verifier_task_dependencies(verification_state):
    task = VerifierTaskFactory.create(verification_state)

    formal_task = next(
        item
        for item in verification_state["tasks"].values()
        if item.assigned_to == AgentRole.FORMAL_SPECIFIER
    )

    coder_task = next(
        item
        for item in verification_state["tasks"].values()
        if item.assigned_to == AgentRole.CODER
    )

    assert task.dependencies == [
        formal_task.task_id,
        coder_task.task_id
    ]


def test_verifier_artifact_payload(verification_state):
    task = VerifierTaskFactory.create(verification_state)

    artifacts = task.input_data["code_artifacts"]

    assert len(artifacts) == 1

    artifact = ModuleCodeArtifact.model_validate(
        artifacts[0]
    )

    assert artifact.module_name == "calculator"
    assert artifact.task_id in task.dependencies
    assert artifact.files[0].file_path == "calculator.py"
    assert artifact.files[0].content == (
        "def calculate():\n    return 10\n"
    )


def test_reject_invalid_stage(verification_state):
    verification_state["current_stage"] = (
        WorkflowStage.CODING.value
    )

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_failed_workflow(verification_state):
    verification_state["workflow_status"] = (
        WorkflowStatus.FAILED.value
    )

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_missing_architecture(verification_state):
    verification_state["architecture"] = None

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_missing_specification(verification_state):
    verification_state["formal_specification"] = None

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_specification_identity_mismatch(
    verification_state
):
    from uuid import uuid4

    verification_state["formal_specification"].task_id = (
        uuid4()
    )

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_specification_result_mismatch(
    verification_state
):
    verification_state[
        "formal_specification"
    ].constraints[0].expression = "(>= result 100)"

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_reject_duplicate_verifier_task(verification_state):
    task = VerifierTaskFactory.create(verification_state)

    verification_state["tasks"][str(task.task_id)] = task

    with pytest.raises(ValueError):
        VerifierTaskFactory.create(verification_state)


def test_state_immutability(verification_state):
    original = deepcopy(verification_state)

    VerifierTaskFactory.create(verification_state)

    assert verification_state == original


def test_payload_isolation(verification_state):
    original = deepcopy(verification_state)

    task = VerifierTaskFactory.create(verification_state)

    task.input_data["code_artifacts"][0]["files"][0][
        "content"
    ] = "modified"

    task.input_data["requirement"][
        "description"
    ] = "Modified requirement description."

    assert verification_state == original
