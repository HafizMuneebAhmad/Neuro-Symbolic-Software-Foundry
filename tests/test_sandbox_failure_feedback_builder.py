from uuid import uuid4

from foundry.core.sandbox_failure_feedback_builder import SandboxFailureFeedbackBuilder
from foundry.schemas.sandbox_execution import SandboxExecutionReport, SandboxExecutionResult


def make_report(**overrides):
    task_id = uuid4()
    checks = {}

    for name in ("pytest", "mypy", "ruff", "compile"):
        fields = {"status": "passed", "exit_code": 0}
        fields.update(overrides.get(name, {}))
        checks[name] = SandboxExecutionResult(
            task_id=task_id,
            duration_seconds=0.1,
            **fields,
        )

    return SandboxExecutionReport(task_id=task_id, checks=checks)


def test_reports_each_unsuccessful_check_in_execution_order():
    report = make_report(
        compile={
            "status": "failed",
            "exit_code": 1,
            "stdout": "Compiling balance.py",
            "stderr": "SyntaxError on line 8",
        },
        mypy={"status": "timed_out", "exit_code": None},
        pytest={"status": "error", "exit_code": None, "stderr": "DockerException"},
    )

    items = SandboxFailureFeedbackBuilder.build(report)

    assert [(item.check_name, item.message) for item in items] == [
        (
            "compile",
            "compile: failed (exit code 1)\n"
            "stdout:\nCompiling balance.py\nstderr:\nSyntaxError on line 8",
        ),
        ("mypy", "mypy: timed_out"),
        ("pytest", "pytest: error\nstderr:\nDockerException"),
    ]
    for item in items:
        assert item.source == "sandbox"
        assert item.source_task_id == report.task_id
        assert item.artifact_id is None
        assert item.file_path is None


def test_clean_report_produces_no_repair_feedback():
    assert SandboxFailureFeedbackBuilder.build(make_report()) == []