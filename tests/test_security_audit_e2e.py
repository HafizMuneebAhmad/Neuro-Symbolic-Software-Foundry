import asyncio
from copy import deepcopy
from uuid import uuid4
from unittest.mock import AsyncMock, Mock

import pytest

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.agents.security_rule import SecurityRule
from foundry.agents.security_rule_registry import SecurityRuleRegistry
from foundry.agents.security_scanning_engine import SecurityScanError, SecurityScanningEngine
from foundry.agents.verifier_agent import VerifierAgent
from foundry.core.config import ExecutionPolicy, OrchestratorConfig
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.code_artifact import ModuleCodeDraft
from foundry.schemas.formal_specification_draft import FormalSpecificationDraft
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.security_audit_report import SecurityAuditReport, SecurityAuditStatus
from foundry.schemas.security_finding import SecuritySeverity
from foundry.schemas.verification_report import VerificationStatus


AUDITOR = AgentRole.SECURITY_AUDITOR
TARGET = "def increment(x: int) -> int:\n    return x + 1\n"
CLEAN = "def _sample():\n    return 1\n"
SAMPLE_TOKEN = "fixture-only-do-not-log"
# These are source strings for AST inspection. The tested property targets counter.py.
FLAGGED = (
    "def _sample():\n"
    "    import csv\n"
    f'    password = api_key = "{SAMPLE_TOKEN}"\n'
    '    eval("1")\n'
    '    open("../example.txt")\n'
)


def fixed_model(output):
    model = Mock()
    structured = model.with_structured_output.return_value
    structured.invoke.return_value = output
    structured.ainvoke = AsyncMock(return_value=output)
    return model


async def run_to_verification(sample=CLEAN, *, target=TARGET, auditor=None):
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
    spec = FormalSpecificationDraft.model_validate({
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
        ],
    })
    registry = AgentRegistry()
    for agent in (
        ArchitectAgent(fixed_model(architecture)),
        FormalSpecifierAgent(fixed_model(spec)),
        CoderAgent(fixed_model(draft)),
        VerifierAgent(),
    ):
        registry.register(agent)
    if auditor is not None:
        registry.register(auditor)

    config = OrchestratorConfig(
        default_policy=ExecutionPolicy(max_retries=0, retry_delay_seconds=0),
        agent_policies={AUDITOR: ExecutionPolicy(max_retries=1, retry_delay_seconds=0)},
    )
    app = FoundryOrchestrator(registry, config)
    state = app.initialize(requirement)
    for stage in (app.run_architecture, app.run_formal_specification, app.run_coding):
        state = await stage(state)
        assert state["workflow_status"] == WorkflowStatus.RUNNING, (stage.__name__, state["errors"])
    return app, await app.run_verification(state)


async def run_audit(sample=CLEAN, *, auditor=None):
    app, state = await run_to_verification(sample, auditor=auditor)
    assert state["current_stage"] == WorkflowStage.SECURITY_AUDIT, state["errors"]
    assert state["workflow_status"] == WorkflowStatus.RUNNING, state["errors"]
    proof, = state["verification_reports"].values()
    assert proof.status == VerificationStatus.PROVEN
    assert app.registry.contains(AUDITOR) == (auditor is not None)

    before = deepcopy(state)
    final = await app.run_security_audit(state)
    assert state == before, "The audit mutated its input state."
    FoundryStateValidator.validate(final)
    assert final["verification_reports"] == before["verification_reports"]
    assert final["human_approved"] is None

    registered = app.registry.get(AUDITOR)
    assert isinstance(registered, SecurityAuditorAgent)
    if auditor is not None:
        assert registered is auditor
    task, = [t for t in final["tasks"].values() if t.assigned_to == AUDITOR]
    assert task.dependencies == [proof.task_id]
    results = [r for r in final["agent_results"].values() if r.task_id == task.task_id]
    assert results and all(r.agent == AUDITOR for r in results)
    return final, task, proof, results


def read_report(task, proof, results):
    result, = [r for r in results if r.status == AgentResultStatus.SUCCESS]
    report = SecurityAuditReport.model_validate(result.output_data["security_audit_report"])
    assert report.task_id == task.task_id
    assert report.verification_report_id == proof.report_id
    assert report.files_scanned == 2
    return report


@pytest.mark.parametrize("flagged", [False, True], ids=["clean", "all-four-rules"])
def test_default_audit_routes_verified_code(flagged):
    final, task, proof, results = asyncio.run(run_audit(FLAGGED if flagged else CLEAN))
    assert task.status == TaskStatus.COMPLETED
    assert len(results) == 1
    report = read_report(task, proof, results)

    if not flagged:
        assert report.findings == ()
        assert report.status == SecurityAuditStatus.PASSED
        assert final["current_stage"] == WorkflowStage.HUMAN_REVIEW
        assert final["workflow_status"] == WorkflowStatus.WAITING_FOR_APPROVAL
        return

    assert report.status == SecurityAuditStatus.BLOCKED
    assert final["current_stage"] == WorkflowStage.SECURITY_AUDIT
    assert final["workflow_status"] == WorkflowStatus.FAILED
    assert any(str(report.report_id) in error for error in final["errors"])
    assert SAMPLE_TOKEN not in report.model_dump_json()
    artifact, = task.input_data["code_artifacts"]
    assert all(str(f.artifact_id) == artifact["artifact_id"] for f in report.findings)
    assert all(f.file_path == "sample.py" for f in report.findings)
    # Both assignment targets on line 3 produce the same finding. Persist it once.
    assert [(f.rule_id, f.line_number, f.severity) for f in report.findings] == [
        ("SEC002", 4, SecuritySeverity.CRITICAL),
        ("SEC004", 2, SecuritySeverity.HIGH),
        ("SEC001", 3, SecuritySeverity.HIGH),
        ("SEC003", 5, SecuritySeverity.HIGH),
    ]


class AdvisoryRule(SecurityRule):
    rule_id = "TEST_REVIEW"
    severity = SecuritySeverity.MEDIUM

    def analyze(self, context):
        if context.file_path == "sample.py":
            return [self.create_finding(context, 1, "Review this module.")]
        return []


def test_registered_policy_is_used_for_scan_and_independent_validation():
    rules = SecurityRuleRegistry()
    rules.register(AdvisoryRule())
    auditor = SecurityAuditorAgent(SecurityScanningEngine(registry=rules))
    final, task, proof, results = asyncio.run(run_audit(auditor=auditor))
    report = read_report(task, proof, results)
    finding, = report.findings
    assert (finding.rule_id, finding.severity) == ("TEST_REVIEW", SecuritySeverity.MEDIUM)
    assert report.status == SecurityAuditStatus.PASSED
    assert final["current_stage"] == WorkflowStage.HUMAN_REVIEW
    assert final["workflow_status"] == WorkflowStatus.WAITING_FOR_APPROVAL


@pytest.mark.parametrize("field", ["findings", "files_scanned", "task_id", "verification_report_id"])
def test_rejects_tampered_report_before_review(field):
    class TamperingAuditor(SecurityAuditorAgent):
        async def execute(self, task):
            result = await super().execute(task)
            payload = result.output_data["security_audit_report"]
            assert payload["findings"]
            payload[field] = {
                "findings": [], "files_scanned": 1,
                "task_id": str(uuid4()), "verification_report_id": str(uuid4()),
            }[field]
            return result

    final, task, _, results = asyncio.run(run_audit(FLAGGED, auditor=TamperingAuditor()))
    assert task.status == TaskStatus.COMPLETED
    assert [r.status for r in results] == [AgentResultStatus.SUCCESS]
    assert final["current_stage"] == WorkflowStage.SECURITY_AUDIT
    assert final["workflow_status"] == WorkflowStatus.FAILED
    assert any("audit report validation failed" in e.lower() for e in final["errors"])


class FailingScanner(SecurityScanningEngine):
    def __init__(self, failures):
        super().__init__()
        self.failures = failures
        self.calls = 0

    def scan(self, artifacts):
        self.calls += 1
        if self.calls <= self.failures:
            raise SecurityScanError("Test scanner unavailable.")
        return super().scan(artifacts)


@pytest.mark.parametrize("failures", [1, 2], ids=["retry-recovers", "retry-exhausted"])
def test_scan_failure_and_retry(failures):
    engine = FailingScanner(failures)
    final, task, proof, results = asyncio.run(run_audit(auditor=SecurityAuditorAgent(engine)))
    assert task.retry_count == 1
    assert len(results) == 2
    failed = [r for r in results if r.status == AgentResultStatus.FAILURE]
    assert len(failed) == failures
    assert all("security_audit_report" not in r.output_data for r in failed)

    if failures == 1:
        assert engine.calls == 3  # Failed attempt, successful retry, independent rescan.
        assert task.status == TaskStatus.COMPLETED
        assert read_report(task, proof, results).status == SecurityAuditStatus.PASSED
        assert final["current_stage"] == WorkflowStage.HUMAN_REVIEW
        assert final["workflow_status"] == WorkflowStatus.WAITING_FOR_APPROVAL
    else:
        assert engine.calls == 2
        assert task.status == TaskStatus.FAILED
        assert final["current_stage"] == WorkflowStage.SECURITY_AUDIT
        assert final["workflow_status"] == WorkflowStatus.FAILED


def test_failed_verification_cannot_start_audit():
    async def scenario():
        app, state = await run_to_verification(target=TARGET.replace("x + 1", "x - 1"))
        proof, = state["verification_reports"].values()
        assert proof.status == VerificationStatus.COUNTEREXAMPLE_FOUND
        assert state["workflow_status"] == WorkflowStatus.FAILED
        before = deepcopy(state)
        with pytest.raises(ValueError):
            await app.run_security_audit(state)
        assert state == before
        assert not app.registry.contains(AUDITOR)
        assert all(t.assigned_to != AUDITOR for t in state["tasks"].values())

    asyncio.run(scenario())


def test_changed_verifier_input_cannot_reuse_proven_report():
    async def scenario():
        app, state = await run_to_verification()
        proof, = state["verification_reports"].values()
        assert proof.status == VerificationStatus.PROVEN
        assert state["current_stage"] == WorkflowStage.SECURITY_AUDIT
        # Simulate stale verifier input while the coder's persisted artifact is intact.
        changed = deepcopy(state)
        task = changed["tasks"][str(proof.task_id)]
        artifact, = task.input_data["code_artifacts"]
        source = next(f for f in artifact["files"] if f["file_path"] == "counter.py")
        source["content"] = source["content"].replace("x + 1", "x - 1")
        before = deepcopy(changed)
        with pytest.raises(ValueError):
            await app.run_security_audit(changed)
        assert changed == before
        assert not app.registry.contains(AUDITOR)
        assert all(t.assigned_to != AUDITOR for t in changed["tasks"].values())

    asyncio.run(scenario())