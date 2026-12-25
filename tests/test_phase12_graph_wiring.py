import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.verifier_agent import VerifierAgent
from foundry.core.config import ExecutionPolicy, OrchestratorConfig
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.repair_attempt_policy import RepairAttemptPolicy
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import SandboxExecutionReport


def model(*responses):
    client = Mock()
    client.with_structured_output.return_value.ainvoke = AsyncMock(
        side_effect=responses
    )
    return client


def passed_checks(request, **kwargs):
    assert request.task_id == kwargs["expected_task_id"]
    assert request.artifacts == kwargs["expected_artifacts"]
    return SandboxExecutionReport(
        task_id=request.task_id,
        checks={
            name: dict(
                task_id=request.task_id,
                status="passed",
                exit_code=0,
                duration_seconds=0,
            )
            for name in ("compile", "pytest", "ruff", "mypy")
        },
    )


def draft(body, *, flagged=False):
    code = "def increment(x):\n    " + (
        "return x + 1" if body == "blocked import" else body
    )
    return {
        "files": [
            {"file_path": "arithmetic.py", "content": code + "\n"},
            {
                "file_path": "helpers.py",
                "content": "import random\n"
                if flagged or body == "blocked import"
                else "",
            },
        ]
    }


def run_graph(budget, *drafts):
    module = dict(
        name="arithmetic",
        purpose="Implement integer increments.",
        public_interfaces=["increment"],
        files=["arithmetic.py", "helpers.py"],
    )
    architect = model(
        dict(
            project_name="Calculator",
            project_description="A tiny integer increment library.",
            modules=[module],
            entrypoints=["arithmetic"],
        )
    )
    specifier = model(
        dict(
            constraints=[
                dict(
                    constraint_id="increment_post",
                    description="Result must be one greater than input.",
                    expression="(= result (+ x 1))",
                    constraint_type="postcondition",
                    variables=["x", "result"],
                )
            ]
        )
    )

    coder = model(*drafts)
    registry = AgentRegistry()
    for agent in (
        ArchitectAgent(architect),
        FormalSpecifierAgent(specifier),
        CoderAgent(coder),
        VerifierAgent(),
    ):
        registry.register(agent)
    config = OrchestratorConfig(default_policy=ExecutionPolicy(max_retries=0))
    orchestrator = FoundryOrchestrator(
        registry, config, repair_policy=RepairAttemptPolicy(max_repair_attempts=budget)
    )
    sandbox = Mock()
    sandbox.run.side_effect = passed_checks
    runner = FoundryWorkflowRunner(orchestrator, sandbox)
    state = asyncio.run(
        runner.run(
            RequirementInput(
                description="Implement integer increment as a Python module.",
                acceptance_criteria=["Return the integer plus one."],
            )
        )
    )

    return state, coder, sandbox


@pytest.mark.parametrize(
    ("initial", "repair", "budget", "expected", "source"),
    [
        ("return x", "return x + 1", 3, "waiting_for_approval", "verification"),
        ("blocked import", "return x + 1", 3, "waiting_for_approval", "security_audit"),
        ("return x", "return x", 3, "failed", "verification"),
        ("return x", "return x + 1", 0, "failed", None),
    ],
)
def test_graph_repair(initial, repair, budget, expected, source):
    state, coder, sandbox = run_graph(budget, draft(initial), draft(repair))
    assert state["workflow_status"] == expected, (
        state["errors"],
        [r.error_message for r in state["agent_results"].values() if r.error_message],
    )
    calls = coder.with_structured_output.return_value.ainvoke.await_args_list
    assert len(calls) == (2 if source else 1)
    if source:
        payload = json.loads(calls[1].args[0][-1].content)
        assert payload["repair_context"]["attempt"]["feedback"][0]["source"] == source
    if expected == "waiting_for_approval":
        assert len(state["verification_reports"]) == 2
        assert (
            sandbox.run.call_args.args[0].artifacts[0].files[0].content
            == draft(repair)["files"][0]["content"]
        )
    else:
        assert ("unchanged_source" if budget else "budget exhausted") in state[
            "errors"
        ][-1]
        sandbox.run.assert_not_called()


def test_verification_then_audit_repairs_reach_human_review():
    state, coder, sandbox = run_graph(
        2,
        draft("return x", flagged=True),
        draft("return x + 1", flagged=True),
        draft("return x + 1"),
    )

    assert (
        state["current_stage"],
        state["workflow_status"],
        state["human_approved"],
    ) == ("human_review", "waiting_for_approval", None), state["errors"]
    initial_call, first_call, second_call = (
        coder.with_structured_output.return_value.ainvoke.await_args_list
    )
    assert "repair_context" not in json.loads(initial_call.args[0][-1].content)
    first, second = [
        json.loads(call.args[0][-1].content)["repair_context"]
        for call in (first_call, second_call)
    ]
    for context, number, source, path in (
        (first, 1, "verification", "arithmetic.py"),
        (second, 2, "security_audit", "helpers.py"),
    ):
        attempt = context["attempt"]
        assert attempt["attempt_number"] == number
        assert (
            attempt["parent_artifact_id"] == context["parent_artifact"]["artifact_id"]
        )
        assert {(f["source"], f["file_path"]) for f in attempt["feedback"]} == {
            (source, path)
        }

    sandbox.run.assert_called_once()
    (final_artifact,) = sandbox.run.call_args.args[0].artifacts
    final_task = state["tasks"][str(final_artifact.task_id)]
    middle_task = state["tasks"][str(final_task.parent_task_id)]
    assert str(middle_task.task_id) == second["parent_artifact"]["task_id"]
    assert str(middle_task.parent_task_id) == first["parent_artifact"]["task_id"]
    assert (
        len(
            {
                str(final_artifact.artifact_id),
                first["parent_artifact"]["artifact_id"],
                second["parent_artifact"]["artifact_id"],
            }
        )
        == 3
    )
    assert [r.status for r in state["verification_reports"].values()].count(
        "proven"
    ) == 2
    assert len(state["verification_reports"]) == 3
    assert {f.file_path: f.content for f in final_artifact.files} == {
        "arithmetic.py": "def increment(x):\n    return x + 1\n",
        "helpers.py": "",
    }
    
@pytest.mark.parametrize(
    ("budget", "original", "revision", "stop_reason"),
    [
        pytest.param(
            1, "return x", "return x + 1", "Repair attempt budget exhausted",
            id="budget-exhausted-after-verification-repair",
        ),
        pytest.param(
            3, "return x + 1", "return 1 + x", "repeated_failure",
            id="same-audit-finding-with-budget-remaining",
        ),
    ],
)
def test_repair_loop_stops(budget, original, revision, stop_reason):
    state, coder, sandbox = run_graph(
        budget,
        draft(original, flagged=True),
        draft(revision, flagged=True),
    )

    assert state["workflow_status"] == "failed"
    assert state["current_stage"] == "security_audit"
    assert stop_reason in state["errors"][-1]
    assert state["human_approved"] is None

    repairs = [
        task for task in state["tasks"].values()
        if "repair_context" in task.input_data
    ]
    assert len(repairs) == 1
    assert repairs[0].status == "completed"
    assert coder.with_structured_output.return_value.ainvoke.await_count == 2
    sandbox.run.assert_not_called()    
