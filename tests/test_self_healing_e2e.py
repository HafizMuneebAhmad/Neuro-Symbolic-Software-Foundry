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
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import SandboxExecutionReport
from foundry.schemas.verification_property import VerificationPlan


def scripted_model(*responses):
    client = Mock()
    client.with_structured_output.return_value.ainvoke = AsyncMock(
        side_effect=responses
    )
    return client


def module_draft(**files):
    return {
        "files": [
            {"file_path": path, "content": source} for path, source in files.items()
        ]
    }


def verification_plan(architecture, specification, artifacts):
    return VerificationPlan(
        specification_id=specification.specification_id,
        properties=[
            {
                "constraint_id": f"{module.name}_post",
                "target": {
                    "module_name": module.name,
                    "file_path": module.files[0],
                    "function_name": module.public_interfaces[0],
                    "parameters": ["x"],
                },
            }
            for module in architecture.modules
        ],
    )


@pytest.mark.parametrize(
    "sandbox_passes", [True, False], ids=["human-review", "sandbox-blocks"]
)
def test_cross_module_repair_handoff(monkeypatch, sandbox_passes):
    architect = scripted_model(
        {
            "project_name": "Arithmetic",
            "project_description": "Two modules for integer arithmetic.",
            "entrypoints": ["consumer"],
            "modules": [
                dict(
                    name="base",
                    purpose="Increment an integer.",
                    files=["base.py"],
                    public_interfaces=["increment"],
                ),
                dict(
                    name="consumer",
                    purpose="Return an integer unchanged.",
                    files=["consumer.py", "helper.py"],
                    public_interfaces=["identity"],
                    dependencies=["base"],
                ),
            ],
        }
    )
    specifier = scripted_model(
        {
            "constraints": [
                dict(
                    constraint_id=f"{name}_post",
                    constraint_type="postcondition",
                    description="Check the arithmetic result.",
                    expression=expression,
                    variables=["x", "result"],
                )
                for name, expression in (
                    ("base", "(= result (+ x 1))"),
                    ("consumer", "(= result x)"),
                )
            ]
        }
    )
    good_base = "def increment(x):\n    return x + 1\n"
    consumer = "def identity(x):\n    return x\n"
    coder = scripted_model(
        module_draft(**{"base.py": "def increment(x):\n    return x\n"}),
        module_draft(**{"consumer.py": consumer, "helper.py": "import random\n"}),
        module_draft(**{"base.py": good_base}),
        module_draft(**{"consumer.py": consumer, "helper.py": ""}),
    )
    registry = AgentRegistry()
    for agent in (
        ArchitectAgent(architect),
        FormalSpecifierAgent(specifier),
        CoderAgent(coder),
        VerifierAgent(plan_provider=verification_plan),
    ):
        registry.register(agent)

    def sandbox_run(request, *, expected_task_id, expected_artifacts):
        assert request.task_id == expected_task_id
        assert request.artifacts == expected_artifacts
        checks = {}
        for check in ("compile", "ruff", "mypy", "pytest"):
            passed = sandbox_passes or check != "pytest"
            checks[check] = dict(
                task_id=request.task_id,
                duration_seconds=0.0,
                status="passed" if passed else "failed",
                exit_code=0 if passed else 1,
            )
        return SandboxExecutionReport(task_id=request.task_id, checks=checks)

    sandbox = Mock()
    sandbox.run.side_effect = sandbox_run
    review = Mock(side_effect=OrchestratorNodes.human_review)
    monkeypatch.setattr(
        OrchestratorNodes, "human_review", lambda self, state: review(self, state)
    )
    orchestrator = FoundryOrchestrator(
        registry,
        OrchestratorConfig(default_policy=ExecutionPolicy(max_retries=0)),
        repair_policy=RepairAttemptPolicy(max_repair_attempts=2),
    )
    runner = FoundryWorkflowRunner(orchestrator, sandbox)
    state = asyncio.run(
        runner.run(
            RequirementInput(
                description="Implement both integer arithmetic modules.",
                acceptance_criteria=[
                    "Increment and identity satisfy their postconditions."
                ],
            )
        )
    )

    assert state["workflow_status"] == (
        "waiting_for_approval" if sandbox_passes else "failed"
    ), state["errors"]
    assert state["human_approved"] is None
    assert review.call_count == int(sandbox_passes)
    sandbox.run.assert_called_once()
    request = sandbox.run.call_args.args[0]
    base, dependent = request.artifacts
    persisted = state["sandbox_reports"][str(request.task_id)]
    assert persisted.status == ("passed" if sandbox_passes else "failed")

    calls = coder.with_structured_output.return_value.ainvoke.await_args_list
    payloads = [json.loads(call.args[0][-1].content) for call in calls]
    assert [p["module"]["name"] for p in payloads] == [
        "base",
        "consumer",
        "base",
        "consumer",
    ]
    (old_base,) = payloads[1]["dependency_artifacts"]
    assert old_base == payloads[2]["repair_context"]["parent_artifact"]
    assert old_base["artifact_id"] != str(base.artifact_id)
    assert payloads[3]["dependency_artifacts"] == [base.model_dump(mode="json")]
    assert base.task_id in state["tasks"][str(dependent.task_id)].dependencies
    assert base.files[0].content == good_base
    assert {f.file_path: f.content for f in dependent.files} == {
        "consumer.py": consumer,
        "helper.py": "",
    }

    for payload, source, path in zip(
        payloads[2:], ["verification", "security_audit"], ["base.py", "helper.py"]
    ):
        context = payload["repair_context"]
        attempt = context["attempt"]
        assert (
            attempt["attempt_number"] == 1
        )  # Each module receives its first revision.
        assert (
            attempt["parent_artifact_id"] == context["parent_artifact"]["artifact_id"]
        )
        assert {(f["source"], f["file_path"]) for f in attempt["feedback"]} == {
            (source, path)
        }

    reports = list(state["verification_reports"].values())
    assert sorted(r.status for r in reports) == [
        "counterexample_found",
        "proven",
        "proven",
    ]
    final_snapshot = [a.model_dump(mode="json") for a in request.artifacts]
    (current_verifier,) = [
        t
        for t in state["tasks"].values()
        if t.assigned_to == "verifier"
        and t.input_data["code_artifacts"] == final_snapshot
    ]
    (final_report,) = [r for r in reports if r.task_id == current_verifier.task_id]
    assert final_report.status == "proven"
    audits = [t for t in state["tasks"].values() if t.assigned_to == "security_auditor"]
    assert len(audits) == 2
    (final_audit,) = [t for t in audits if t.dependencies == [current_verifier.task_id]]
    assert final_audit.input_data["verification_report"] == final_report.model_dump(
        mode="json"
    )
    assert final_audit.input_data["code_artifacts"] == final_snapshot
