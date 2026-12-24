from uuid import uuid4

import pytest

from foundry.graph.sandbox_report_synchronizer import SandboxReportSynchronizer
from foundry.graph.state_factory import FoundryStateFactory
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionResult,
)


@pytest.fixture
def state():
    return FoundryStateFactory.create_initial_state(
        RequirementInput(
            description="Build a Python function that adds two integers.",
            acceptance_criteria=["Returns the sum of two integers."],
        )
    )


def make_report():
    task_id = uuid4()

    return SandboxExecutionReport(
        task_id=task_id,
        checks={
            check: SandboxExecutionResult(
                task_id=task_id,
                status="passed",
                exit_code=0,
                duration_seconds=0.1,
            )
            for check in ("pytest", "ruff", "mypy", "compile")
        },
    )


def test_synchronize_merges_reports(state):
    first = make_report()
    second = make_report()

    updated = SandboxReportSynchronizer.synchronize(
        state, first, expected_task_id=first.task_id
    )
    merged = SandboxReportSynchronizer.synchronize(
        updated, second, expected_task_id=second.task_id
    )

    assert state["sandbox_reports"] == {}
    assert updated["sandbox_reports"] == {str(first.task_id): first}
    assert merged["sandbox_reports"] == {
        str(first.task_id): first,
        str(second.task_id): second,
    }
    assert merged["sandbox_reports"][str(second.task_id)] is not second


def test_synchronize_rejects_wrong_task_id(state):
    with pytest.raises(ValueError, match="Sandbox report task ID mismatch"):
        SandboxReportSynchronizer.synchronize(
            state, make_report(), expected_task_id=uuid4()
        )

    assert state["sandbox_reports"] == {}