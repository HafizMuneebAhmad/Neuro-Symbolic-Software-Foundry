import asyncio

from copy import deepcopy
from uuid import uuid4

import pytest

from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow import WorkflowStage, WorkflowStatus

from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer
)

from foundry.agents.architect_task_factory import ArchitectTaskFactory

from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)

from foundry.agents.coder_task_factory import CoderTaskFactory
from foundry.agents.verifier_task_factory import VerifierTaskFactory
from foundry.agents.verifier_agent import VerifierAgent

from foundry.agents.property_testing_engine import (
    PropertyTestingEngine
)

from foundry.schemas.requirements import RequirementInput

from foundry.schemas.architecture import (
    ArchitectureSchema,
    ModuleSpec
)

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
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus
)


def make_state(
    source="def calculate(x):\n    return x + 1\n",
    precondition="(>= x 0)"
):

    requirement = RequirementInput(
        description=(
            "Implement a function returning "
            "a non-negative integer."
        ),
        acceptance_criteria=[
            "Result must be non-negative."
        ]
    )

    architecture = ArchitectureSchema(
        project_name="calculator_project",
        project_description="Integer calculation utility project.",
        modules=[
            ModuleSpec(
                name="calculator",
                purpose="Perform integer calculations.",
                files=["calculator.py"],
                public_interfaces=["calculate"]
            )
        ],
        entrypoints=["calculator"]
    )

    architect_task = ArchitectTaskFactory.create(
        requirement
    )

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
                constraint_id="PRE_001",
                description="Define the valid input domain.",
                expression=precondition,
                constraint_type=ConstraintType.PRECONDITION,
                variables=["x"]
            ),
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
                content=source
            )
        ]
    )

    architect_result = AgentResult(
        task_id=architect_task.task_id,
        agent=AgentRole.ARCHITECT,
        status=AgentResultStatus.SUCCESS,
        execution_time_ms=10,
        output_data={
            "architecture": architecture.model_dump(
                mode="json"
            ),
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
                "PRE_001": "sat",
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
            "code_artifact": artifact.model_dump(
                mode="json"
            ),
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

    verifier_task = VerifierTaskFactory.create(
        state
    )

    verifier_task.status = TaskStatus.RUNNING

    agent = VerifierAgent(
        testing_engine=PropertyTestingEngine(
            max_examples=50
        )
    )

    verifier_result = asyncio.run(
        agent.execute(verifier_task)
    )

    verifier_task.status = TaskStatus.COMPLETED

    state["tasks"][
        str(verifier_task.task_id)
    ] = verifier_task

    state["agent_results"][
        str(verifier_result.result_id)
    ] = verifier_result

    return (
        state,
        verifier_task.task_id,
        verifier_result.result_id
    )


@pytest.fixture
def verification_state():
    return make_state()


def get_payload(
    state,
    result_id
):
    return state["agent_results"][
        str(result_id)
    ].output_data


def synchronize(state, task_id):
    return VerificationReportStateSynchronizer.synchronize(
        state,
        task_id
    )


def test_synchronize_proven_report(
    verification_state
):

    state, task_id, _ = verification_state

    updated = synchronize(
        state,
        task_id
    )

    assert len(
        updated["verification_reports"]
    ) == 1

    report = next(
        iter(updated["verification_reports"].values())
    )

    assert isinstance(report, VerificationReport)
    assert report.task_id == task_id
    assert report.status == VerificationStatus.PROVEN
    assert report.properties_checked == 1
    assert report.properties_passed == 1


def test_synchronize_counterexample_report():

    state, task_id, _ = make_state(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )

    updated = synchronize(
        state,
        task_id
    )

    report = next(
        iter(updated["verification_reports"].values())
    )

    assert (
        report.status
        == VerificationStatus.COUNTEREXAMPLE_FOUND
    )

    assert len(report.counterexamples) == 1

    assert report.counterexamples[0]["inputs"] == {
        "x": 0
    }


def test_synchronize_unknown_report():

    state, task_id, _ = make_state(
        precondition="(> x 10000)"
    )

    updated = synchronize(
        state,
        task_id
    )

    report = next(
        iter(updated["verification_reports"].values())
    )

    assert report.status == VerificationStatus.UNKNOWN
    assert report.properties_passed == 0


def test_invalid_stage(
    verification_state
):

    state, task_id, _ = verification_state

    state["current_stage"] = (
        WorkflowStage.CODING.value
    )

    with pytest.raises(ValueError):

        synchronize(
            state,
            task_id
        )


def test_invalid_workflow_status(
    verification_state
):

    state, task_id, _ = verification_state

    state["workflow_status"] = (
        WorkflowStatus.FAILED.value
    )

    with pytest.raises(ValueError):

        synchronize(
            state,
            task_id
        )


def test_missing_verifier_task(
    verification_state
):

    state, _, _ = verification_state

    with pytest.raises(
        KeyError,
        match="Verifier task not found"
    ):

        synchronize(
            state,
            uuid4()
        )


def test_invalid_task_role(
    verification_state
):

    state, _, _ = verification_state

    coder_task = next(
        task
        for task in state["tasks"].values()
        if task.assigned_to == AgentRole.CODER
    )

    with pytest.raises(
        ValueError,
        match="Invalid verifier task role"
    ):

        synchronize(
            state,
            coder_task.task_id
        )


def test_missing_result_payload(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    del payload["verification_plan"]

    with pytest.raises(
        ValueError,
        match="Incomplete verifier result payload"
    ):

        synchronize(
            state,
            task_id
        )


def test_requirement_mismatch(
    verification_state
):

    state, task_id, _ = verification_state

    state["tasks"][
        str(task_id)
    ].input_data["requirement"]["description"] = (
        "Implement a different mathematical function."
    )

    with pytest.raises(
        ValueError,
        match="Verifier requirement mismatch"
    ):

        synchronize(
            state,
            task_id
        )


def test_artifact_mismatch(
    verification_state
):

    state, task_id, _ = verification_state

    state["tasks"][
        str(task_id)
    ].input_data["code_artifacts"][0]["files"][0][
        "content"
    ] = (
        "def calculate(x):\n"
        "    return x - 100\n"
    )

    with pytest.raises(
        ValueError,
        match="Verifier code artifacts mismatch"
    ):

        synchronize(
            state,
            task_id
        )


def test_report_identity_mismatch(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["verification_report"]["task_id"] = str(
        uuid4()
    )

    with pytest.raises(
        ValueError,
        match="Verification report task identity mismatch"
    ):

        synchronize(
            state,
            task_id
        )


def test_duplicate_report(
    verification_state
):

    state, task_id, _ = verification_state

    updated = synchronize(
        state,
        task_id
    )

    with pytest.raises(
        ValueError,
        match="Verification report already exists"
    ):

        synchronize(
            updated,
            task_id
        )


def test_incomplete_property_coverage(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"] = []

    with pytest.raises(
        ValueError,
        match="Incomplete property result coverage"
    ):

        synchronize(
            state,
            task_id
        )


def test_property_identity_mismatch(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"][0][
        "property_id"
    ] = str(uuid4())

    with pytest.raises(
        ValueError,
        match="Property result identity mismatch"
    ):

        synchronize(
            state,
            task_id
        )


def test_invalid_certificate(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"][0][
        "certificate"
    ]["digest"] = "0" * 64

    with pytest.raises(
        ValueError,
        match="Proof certificate replay failed"
    ):

        synchronize(
            state,
            task_id
        )


def test_missing_certificate(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"][0][
        "certificate"
    ] = None

    with pytest.raises(
        ValueError,
        match="Passed property requires proof certificate"
    ):

        synchronize(
            state,
            task_id
        )


def test_invalid_counterexample():

    state, task_id, result_id = make_state(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"][0][
        "counterexample"
    ]["actual_result"] = -100

    with pytest.raises(
        ValueError,
        match="violates implementation relation"
    ):

        synchronize(
            state,
            task_id
        )


def test_invalid_solver_status(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["property_results"][0][
        "counterexample_status"
    ] = "sat"

    with pytest.raises(
        ValueError,
        match="Inconsistent proof solver status"
    ):

        synchronize(
            state,
            task_id
        )


def test_report_aggregation_mismatch(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    payload = get_payload(
        state,
        result_id
    )

    payload["verification_report"][
        "properties_checked"
    ] = 2

    with pytest.raises(
        ValueError,
        match="Verification report aggregation mismatch"
    ):

        synchronize(
            state,
            task_id
        )


def test_state_immutability(
    verification_state
):

    state, task_id, _ = verification_state

    original = deepcopy(state)

    updated = synchronize(
        state,
        task_id
    )

    assert state == original
    assert state["verification_reports"] == {}
    assert len(updated["verification_reports"]) == 1


def test_report_isolation(
    verification_state
):

    state, task_id, result_id = (
        verification_state
    )

    updated = synchronize(
        state,
        task_id
    )

    report = next(
        iter(updated["verification_reports"].values())
    )

    report.execution_time_ms = 999

    payload = get_payload(
        state,
        result_id
    )

    assert (
        payload["verification_report"][
            "execution_time_ms"
        ] != 999
    )


def test_workflow_stage_unchanged(
    verification_state
):

    state, task_id, _ = verification_state

    updated = synchronize(
        state,
        task_id
    )

    assert (
        updated["current_stage"]
        == WorkflowStage.VERIFICATION
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.RUNNING
    )


def test_existing_records_preserved(
    verification_state
):

    state, task_id, _ = verification_state

    updated = synchronize(
        state,
        task_id
    )

    assert updated["tasks"] == state["tasks"]

    assert (
        updated["agent_results"]
        == state["agent_results"]
    )

    assert updated["architecture"] == state["architecture"]

    assert (
        updated["formal_specification"]
        == state["formal_specification"]
    )
