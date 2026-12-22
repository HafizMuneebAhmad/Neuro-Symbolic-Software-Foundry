import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.agents.verifier_agent import VerifierAgent
from foundry.core.config import ExecutionPolicy, OrchestratorConfig
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.code_artifact import ModuleCodeDraft
from foundry.schemas.formal_specification_draft import FormalSpecificationDraft
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.security_audit_report import SecurityAuditReport, SecurityAuditStatus
from foundry.schemas.verification_report import VerificationStatus


TARGET = "def increment(x: int) -> int:\n    return x + 1\n"
CLEAN = "def _sample():\n    return 1\n"
FLAGGED = 'def _sample():\n    api_key = "fixture-only-not-a-real-secret"\n    return 1\n'

ROLES = [
    AgentRole.ARCHITECT,
    AgentRole.FORMAL_SPECIFIER,
    AgentRole.CODER,
    AgentRole.VERIFIER,
    AgentRole.SECURITY_AUDITOR,
]


def fixed_model(output, *, fails=False):
    model = Mock()
    structured = model.with_structured_output.return_value
    structured.invoke.return_value = output
    structured.ainvoke = AsyncMock(return_value=output)

    if fails:
        structured.invoke.side_effect = RuntimeError("Test model failure")
        structured.ainvoke.side_effect = RuntimeError("Test model failure")

    return model


def run_workflow(*, target=TARGET, sample=CLEAN, fail_role=None):
    requirement = RequirementInput(
        description="Implement a function that increments an integer.",
        acceptance_criteria=["increment(x) returns x + 1."],
    )
    architecture = ArchitectureSchema.model_validate({
        "project_name": "counter",
        "project_description": requirement.description,
        "modules": [{
            "name": "counter",
            "purpose": "Provide the integer increment operation.",
            "files": ["counter.py", "sample.py"],
            "public_interfaces": ["increment"],
        }],
        "entrypoints": ["counter"],
    })
    specification = FormalSpecificationDraft.model_validate({
        "constraints": [{
            "constraint_id": "POST_INC",
            "constraint_type": "postcondition",
            "description": "The result equals the input plus one.",
            "expression": "(= result (+ x 1))",
            "variables": ["x", "result"],
        }],
    })
    draft = ModuleCodeDraft.model_validate({
        "files": [
            {"file_path": "counter.py", "content": target},
            {"file_path": "sample.py", "content": sample},
        ]
    })

    registry = AgentRegistry()
    for agent in (
        ArchitectAgent(fixed_model(architecture, fails=fail_role == AgentRole.ARCHITECT)),
        FormalSpecifierAgent(fixed_model(specification, fails=fail_role == AgentRole.FORMAL_SPECIFIER)),
        CoderAgent(fixed_model(draft, fails=fail_role == AgentRole.CODER)),
        VerifierAgent(),
    ):
        registry.register(agent)

    config = OrchestratorConfig(
        default_policy=ExecutionPolicy(max_retries=0, retry_delay_seconds=0)
    )
    orchestrator = FoundryOrchestrator(registry, config)
    runner = FoundryWorkflowRunner(orchestrator)
    final = asyncio.run(runner.run(requirement))

    FoundryStateValidator.validate(final)
    assert final["requirement"] == requirement
    assert final["human_approved"] is None
    return final, registry


def assert_task_chain(state, roles, *, last_failed=False):
    assert len(state["tasks"]) == len(roles)
    assert len(state["agent_results"]) == len(roles)
    tasks = {}

    for index, role in enumerate(roles):
        task, = [t for t in state["tasks"].values() if t.assigned_to == role]
        result, = [r for r in state["agent_results"].values() if r.task_id == task.task_id]
        assert str(task.task_id) in state["tasks"]
        assert str(result.result_id) in state["agent_results"]
        assert result.agent == role
        expected_dependencies = {
            AgentRole.ARCHITECT: [],
            AgentRole.FORMAL_SPECIFIER: [AgentRole.ARCHITECT],
            AgentRole.CODER: [AgentRole.FORMAL_SPECIFIER],
            AgentRole.VERIFIER: [AgentRole.FORMAL_SPECIFIER, AgentRole.CODER],
            AgentRole.SECURITY_AUDITOR: [AgentRole.VERIFIER],
        }
        assert task.dependencies == [
            tasks[dependency].task_id
            for dependency in expected_dependencies[role]
        ]
        failed = last_failed and index == len(roles) - 1
        assert task.status == (TaskStatus.FAILED if failed else TaskStatus.COMPLETED)
        assert result.status == (AgentResultStatus.FAILURE if failed else AgentResultStatus.SUCCESS)
        tasks[role] = task

    return task


@pytest.mark.parametrize("blocked", [False, True], ids=["clean", "blocked"])
def test_verified_workflow_security_gate(blocked):
    sample = FLAGGED if blocked else CLEAN
    final, registry = run_workflow(sample=sample)
    audit_task = assert_task_chain(final, ROLES)
    assert final["architecture"] is not None
    assert final["formal_specification"] is not None
    assert CodeArtifactCollector.build(final) == {
        "counter.py": TARGET, "sample.py": sample
    }

    proof, = final["verification_reports"].values()
    assert proof.status == VerificationStatus.PROVEN
    assert proof.properties_checked == proof.properties_passed == 1
    assert proof.proof_certificate

    assert isinstance(registry.get(AgentRole.SECURITY_AUDITOR), SecurityAuditorAgent)
    audit_result, = [
        r for r in final["agent_results"].values()
        if r.task_id == audit_task.task_id
    ]
    report = SecurityAuditReport.model_validate(
        audit_result.output_data["security_audit_report"]
    )
    assert report.task_id == audit_task.task_id
    assert report.verification_report_id == proof.report_id
    assert report.files_scanned == 2

    if blocked:
        assert report.status == SecurityAuditStatus.BLOCKED
        assert any(f.rule_id == "SEC001" for f in report.findings)
        assert final["current_stage"] == WorkflowStage.SECURITY_AUDIT
        assert final["workflow_status"] == WorkflowStatus.FAILED
        assert any(str(report.report_id) in error for error in final["errors"])
    else:
        assert report.status == SecurityAuditStatus.PASSED
        assert not report.findings
        assert final["current_stage"] == WorkflowStage.HUMAN_REVIEW
        assert final["workflow_status"] == WorkflowStatus.WAITING_FOR_APPROVAL
        assert not final["errors"]


def test_counterexample_stops_before_security_audit():
    final, registry = run_workflow(target=TARGET.replace("x + 1", "x - 1"))
    assert_task_chain(final, ROLES[:4])
    proof, = final["verification_reports"].values()
    assert proof.status == VerificationStatus.COUNTEREXAMPLE_FOUND
    assert proof.counterexamples
    assert final["current_stage"] == WorkflowStage.VERIFICATION
    assert final["workflow_status"] == WorkflowStatus.FAILED
    assert final["errors"]
    assert not registry.contains(AgentRole.SECURITY_AUDITOR)


@pytest.mark.parametrize("role, stage, count", [
    (AgentRole.ARCHITECT, WorkflowStage.ARCHITECTURE, 1),
    (AgentRole.FORMAL_SPECIFIER, WorkflowStage.FORMAL_SPECIFICATION, 2),
    (AgentRole.CODER, WorkflowStage.CODING, 3),
])
def test_model_failure_stops_downstream_tasks(role, stage, count):
    final, registry = run_workflow(fail_role=role)
    assert_task_chain(final, ROLES[:count], last_failed=True)
    assert final["current_stage"] == stage
    assert final["workflow_status"] == WorkflowStatus.FAILED
    assert final["errors"]
    assert not final["verification_reports"]
    assert not registry.contains(AgentRole.SECURITY_AUDITOR)
