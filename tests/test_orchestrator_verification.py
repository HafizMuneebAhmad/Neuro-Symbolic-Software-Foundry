from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from foundry.core.orchestrator import FoundryOrchestrator

from foundry.agents.registry import AgentRegistry
from foundry.agents.verifier_agent import VerifierAgent

from foundry.agents.property_testing_engine import (
    PropertyTestingEngine
)

from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus
)

from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer
)

from foundry.schemas.agent_task import (
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResultStatus
)

from foundry.schemas.verification_report import (
    VerificationStatus,
    SolverStatus
)

from test_verification_report_synchronizer import (
    make_state
)


@pytest.fixture
def orchestrator():

    registry = AgentRegistry()

    registry.register(
        VerifierAgent(
            testing_engine=PropertyTestingEngine(
                max_examples=50
            )
        )
    )

    return FoundryOrchestrator(
        registry
    )


def make_preverification_state(
    source="def calculate(x):\n    return x + 1\n",
    precondition="(>= x 0)"
):

    state, task_id, result_id = make_state(
        source=source,
        precondition=precondition
    )

    del state["tasks"][str(task_id)]

    del state["agent_results"][str(result_id)]

    return state


@pytest.fixture
def verification_state():
    return make_preverification_state()


def get_verifier_tasks(state):

    return [
        task
        for task in state["tasks"].values()
        if task.assigned_to == AgentRole.VERIFIER
    ]


def get_verifier_results(state):

    return [
        result
        for result in state["agent_results"].values()
        if result.agent == AgentRole.VERIFIER
    ]


def get_report(state):

    reports = list(
        state["verification_reports"].values()
    )

    assert len(reports) == 1

    return reports[0]


@pytest.mark.asyncio
async def test_run_verification(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    report = get_report(updated)

    assert report.status == VerificationStatus.PROVEN

    assert (
        updated["current_stage"]
        == WorkflowStage.SECURITY_AUDIT
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.RUNNING
    )


@pytest.mark.asyncio
async def test_verifier_task_created(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    tasks = get_verifier_tasks(updated)

    assert len(tasks) == 1

    assert tasks[0].assigned_to == AgentRole.VERIFIER
    assert tasks[0].status == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_verifier_dependencies(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    verifier_task = get_verifier_tasks(
        updated
    )[0]

    expected_dependencies = {
        task.task_id
        for task in verification_state["tasks"].values()
        if task.assigned_to in {
            AgentRole.FORMAL_SPECIFIER,
            AgentRole.CODER
        }
    }

    assert set(
        verifier_task.dependencies
    ) == expected_dependencies


@pytest.mark.asyncio
async def test_verifier_result_persisted(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    results = get_verifier_results(
        updated
    )

    assert len(results) == 1

    result = results[0]

    assert result.status == AgentResultStatus.SUCCESS

    assert set(result.output_data) == {
        "verification_plan",
        "verification_report",
        "property_results"
    }


@pytest.mark.asyncio
async def test_report_identity(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    task = get_verifier_tasks(updated)[0]
    result = get_verifier_results(updated)[0]
    report = get_report(updated)

    assert report.task_id == task.task_id
    assert report.task_id == result.task_id

    assert str(report.report_id) in (
        updated["verification_reports"]
    )


@pytest.mark.asyncio
async def test_synchronization_failure(
    orchestrator,
    verification_state,
    monkeypatch
):

    def reject_report(*args, **kwargs):

        raise ValueError(
            "Invalid proof certificate."
        )

    monkeypatch.setattr(
        VerificationReportStateSynchronizer,
        "synchronize",
        reject_report
    )

    updated = await orchestrator.run_verification(
        verification_state
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.FAILED
    )

    assert (
        updated["current_stage"]
        == WorkflowStage.VERIFICATION
    )

    assert updated["verification_reports"] == {}

    assert any(
        "Verification report synchronization failed"
        in error
        for error in updated["errors"]
    )


@pytest.mark.asyncio
async def test_invalid_stage(
    orchestrator,
    verification_state
):

    verification_state["current_stage"] = (
        WorkflowStage.CODING.value
    )

    with pytest.raises(ValueError):

        await orchestrator.run_verification(
            verification_state
        )


@pytest.mark.asyncio
async def test_failed_workflow_rejected(
    orchestrator,
    verification_state
):

    verification_state["workflow_status"] = (
        WorkflowStatus.FAILED.value
    )

    with pytest.raises(ValueError):

        await orchestrator.run_verification(
            verification_state
        )


@pytest.mark.asyncio
async def test_unregistered_verifier(
    verification_state
):

    orchestrator = FoundryOrchestrator(
        AgentRegistry()
    )

    with pytest.raises(
        (ValueError, RuntimeError, KeyError)
    ):

        await orchestrator.run_verification(
            verification_state
        )

@pytest.mark.asyncio
async def test_missing_formal_specification(
    orchestrator,
    verification_state
):

    verification_state["formal_specification"] = None

    with pytest.raises(ValueError):

        await orchestrator.run_verification(
            verification_state
        )


@pytest.mark.asyncio
async def test_state_immutability(
    orchestrator,
    verification_state
):

    original = deepcopy(
        verification_state
    )

    updated = await orchestrator.run_verification(
        verification_state
    )

    assert verification_state == original

    assert len(
        updated["verification_reports"]
    ) == 1

    assert (
        verification_state["verification_reports"]
        == {}
    )


@pytest.mark.asyncio
async def test_existing_tasks_preserved(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    for task_id, task in (
        verification_state["tasks"].items()
    ):

        assert updated["tasks"][task_id] == task


@pytest.mark.asyncio
async def test_existing_agent_results_preserved(
    orchestrator,
    verification_state
):

    updated = await orchestrator.run_verification(
        verification_state
    )

    for result_id, result in (
        verification_state["agent_results"].items()
    ):

        assert (
            updated["agent_results"][result_id]
            == result
        )


@pytest.mark.asyncio
async def test_no_stage_transition_on_failed_tasks(
    orchestrator,
    verification_state,
    monkeypatch
):

    async def fail_execution(state):

        return orchestrator.fail_workflow(
            state,
            "Verifier execution failed."
        )

    monkeypatch.setattr(
        orchestrator,
        "run_tasks",
        AsyncMock(side_effect=fail_execution)
    )

    updated = await orchestrator.run_verification(
        verification_state
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.FAILED
    )

    assert (
        updated["current_stage"]
        == WorkflowStage.VERIFICATION
    )

    assert updated["verification_reports"] == {}
@pytest.fixture
def counterexample_state():

    return make_preverification_state(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )


@pytest.fixture
def unknown_state():

    return make_preverification_state(
        precondition="(> x 10000)"
    )


@pytest.fixture
def duplicate_verifier_state():

    state, _, _ = make_state()

    return state

@pytest.mark.asyncio
async def test_counterexample_blocks_security_audit(
    orchestrator,
    counterexample_state
):

    updated = await orchestrator.run_verification(
        counterexample_state
    )

    report = get_report(updated)

    assert (
        report.status
        == VerificationStatus.COUNTEREXAMPLE_FOUND
    )

    assert (
        updated["current_stage"]
        == WorkflowStage.VERIFICATION
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.FAILED
    )

    assert len(report.counterexamples) == 1


@pytest.mark.asyncio
async def test_unknown_blocks_security_audit(
    orchestrator,
    unknown_state
):

    updated = await orchestrator.run_verification(
        unknown_state
    )

    report = get_report(updated)

    assert report.status == VerificationStatus.UNKNOWN

    assert (
        updated["current_stage"]
        == WorkflowStage.VERIFICATION
    )

    assert (
        updated["workflow_status"]
        == WorkflowStatus.FAILED
    )


@pytest.mark.asyncio
async def test_duplicate_verifier_rejected(
    orchestrator,
    duplicate_verifier_state
):

    with pytest.raises(ValueError):

        await orchestrator.run_verification(
            duplicate_verifier_state
        )
