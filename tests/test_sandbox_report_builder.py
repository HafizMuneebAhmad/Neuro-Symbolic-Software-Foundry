from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.sandbox.report_builder import SandboxReportBuilder
from foundry.schemas.sandbox_execution import SandboxExecutionResult


@pytest.fixture
def check_results():
    task_id = uuid4()

    results = {
        check: SandboxExecutionResult(
            task_id=task_id,
            status="passed",
            exit_code=0,
            stdout="",
            stderr="",
            duration_seconds=0.1,
        )
        for check in ("pytest", "ruff", "mypy", "compile")
    }

    return task_id, results


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "passed"),
        ({"ruff": ("failed", 1)}, "failed"),
        (
            {"ruff": ("failed", 1), "mypy": ("timed_out", None)},
            "timed_out",
        ),
        (
            {"mypy": ("timed_out", None), "compile": ("error", None)},
            "error",
        ),
    ],
)
def test_report_status(check_results, overrides, expected):
    task_id, results = check_results

    for check, (status, exit_code) in overrides.items():
        results[check] = SandboxExecutionResult(
            task_id=task_id,
            status=status,
            exit_code=exit_code,
            stdout="",
            stderr="",
            duration_seconds=0.1,
        )

    report = SandboxReportBuilder.build(task_id, results)

    assert report.status == expected
    assert report.checks == results
    assert report.checks["pytest"] is not results["pytest"]


def test_report_rejects_missing_check(check_results):
    task_id, results = check_results
    del results["mypy"]

    with pytest.raises(ValidationError, match="Missing sandbox checks: mypy"):
        SandboxReportBuilder.build(task_id, results)


def test_report_rejects_task_id_mismatch(check_results):
    task_id, results = check_results
    results["ruff"].task_id = uuid4()

    with pytest.raises(ValidationError, match="Task ID mismatch.*ruff"):
        SandboxReportBuilder.build(task_id, results)