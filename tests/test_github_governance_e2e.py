import asyncio
import hmac
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from github import Github

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.core.github_auto_merge import ApprovedAutoMerge
from foundry.core.github_check_runs import GitHubCheckRunService
from foundry.core.github_commit_builder import GitHubCommitBuilder
from foundry.core.github_config import GitHubConfig
from foundry.core.github_delivery_store import GitHubDeliveryStore
from foundry.core.github_dispatcher import GitHubWorkflowDispatcher
from foundry.core.github_event_parser import GitHubEventParser
from foundry.core.github_target import GitHubTargetValidator
from foundry.core.github_webhook_signature import (
    GitHubWebhookVerifier,
    WebhookSignatureError,
)
from foundry.core.human_approval_gate import HumanApprovalGateError
from foundry.core.sandbox_status_gate import SandboxGateError
from foundry.schemas.agent_result import AgentResult
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact
from foundry.schemas.github_run import BoundWorkflowRun
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionResult,
)
from foundry.schemas.security_audit_report import SecurityAuditReport
from foundry.schemas.verification_report import VerificationReport


HEAD_SHA = "a" * 40
MERGE_SHA = "b" * 40
SECRET = "local-governance-test-secret"


def make_state(requirement, artifact, *, approved, sandbox_passed):
    verifier = AgentTask(
        assigned_to=AgentRole.VERIFIER,
        description="Verify the generated calculator.",
        status=TaskStatus.COMPLETED,
        input_data={"code_artifacts": [artifact.model_dump(mode="json")]},
    )
    proof = VerificationReport(
        task_id=verifier.task_id,
        status="proven",
        solver_status="unsat",
        proof_certificate="fixture-certificate",
        properties_checked=1,
        properties_passed=1,
        execution_time_ms=1.0,
    )
    auditor = AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit the verified calculator.",
        dependencies=[verifier.task_id],
        status=TaskStatus.COMPLETED,
        input_data={"verification_report": proof.model_dump(mode="json")},
    )
    audit = SecurityAuditReport(
        task_id=auditor.task_id,
        verification_report_id=proof.report_id,
        files_scanned=1,
        findings=(),
    )
    audit_result = AgentResult(
        task_id=auditor.task_id,
        agent=AgentRole.SECURITY_AUDITOR,
        status="success",
        output_data={"security_audit_report": audit.model_dump(mode="json")},
        execution_time_ms=1.0,
    )

    sandbox_id = uuid4()
    checks = {}
    for name in ("compile", "ruff", "mypy", "pytest"):
        failed = name == "pytest" and not sandbox_passed
        checks[name] = SandboxExecutionResult(
            task_id=sandbox_id,
            status="failed" if failed else "passed",
            exit_code=1 if failed else 0,
            duration_seconds=0.1,
        )

    return {
        "requirement": requirement,
        "tasks": {
            str(verifier.task_id): verifier,
            str(auditor.task_id): auditor,
        },
        "verification_reports": {str(proof.report_id): proof},
        "agent_results": {str(audit_result.result_id): audit_result},
        "sandbox_reports": {
            str(sandbox_id): SandboxExecutionReport(
                task_id=sandbox_id,
                checks=checks,
            )
        },
        "human_approved": approved,
        "current_stage": "completed" if approved else "human_review",
        "workflow_status": "completed" if approved else "waiting_for_approval",
    }


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    config = GitHubConfig.model_validate({
        "app": {"app_id": 101, "installation_id": 202},
        "repository": {
            "owner": "foundry-team",
            "name": "demo",
            "base_branch": "main",
            "allow_auto_merge": True,
        },
    })
    monkeypatch.setenv(config.app.webhook_secret_env, SECRET)

    requirement = RequirementInput(
        description="Implement integer addition for the calculator.",
        acceptance_criteria=["Adding 2 and 3 returns 5."],
    )
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="calculator",
        files=[GeneratedFile(file_path="calculator.py", content="value = 5\n")],
    )
    monkeypatch.setattr(CodeArtifactCollector, "collect", Mock(return_value=[artifact]))

    client = Mock(spec=Github)
    repo = client.get_repo.return_value
    repo.id = 4201
    repo.full_name = "foundry-team/demo"

    branch = repo.get_branch.return_value
    branch.name = "main"
    branch.get_required_status_checks.return_value.raw_data = {
        "checks": [{"context": "Foundry / Governance", "app_id": 101}]
    }

    pr = repo.get_pull.return_value
    pr.number = 7
    pr.state = "open"
    pr.draft = False
    pr.base.ref = "main"
    pr.head.sha = HEAD_SHA
    pr.merge.return_value.merged = True
    pr.merge.return_value.sha = MERGE_SHA

    remote = repo.create_check_run.return_value
    remote.id = 9101
    remote.name = "Foundry / Governance"
    remote.head_sha = HEAD_SHA
    remote.external_id = str(requirement.request_id)
    remote.status = "queued"
    remote.raw_data = {"app": {"id": 101}}
    repo.get_check_run.return_value = remote

    parent = repo.get_git_commit.return_value
    parent.sha = HEAD_SHA
    parent.tree.sha = "c" * 40
    repo.get_git_tree.return_value.truncated = False
    repo.get_git_tree.return_value.tree = []
    repo.create_git_tree.return_value.sha = parent.tree.sha

    target = GitHubTargetValidator(config.repository).validate(
        client, full_name=repo.full_name, branch="main"
    )
    runner = AsyncMock()
    dispatcher = GitHubWorkflowDispatcher(
        runner, target, installation_id=config.app.installation_id
    )
    parser = GitHubEventParser(GitHubWebhookVerifier(config.app))
    store = GitHubDeliveryStore(tmp_path / "deliveries.sqlite")

    body = json.dumps({
        "action": "opened",
        "number": 7,
        "installation": {"id": 202},
        "repository": {"id": 4201, "full_name": "foundry-team/demo"},
        "pull_request": {
            "base": {"ref": "main"},
            "head": {"sha": HEAD_SHA},
        },
    }).encode("utf-8")
    signature = "sha256=" + hmac.digest(SECRET.encode(), body, "sha256").hex()
    delivery_id = str(uuid4())

    async def receive(raw_body, header):
        event = parser.parse(
            event_name="pull_request",
            body=raw_body,
            signature_header=header,
        )
        if not store.claim(delivery_id, raw_body):
            return None
        return await dispatcher.dispatch_bound(event, requirement)

    return SimpleNamespace(
        config=config, client=client, repo=repo, pr=pr, remote=remote,
        runner=runner, requirement=requirement, artifact=artifact,
        body=body, signature=signature, receive=receive,
    )


def test_signed_pr_runs_once_and_merges_exact_approved_head(pipeline):
    p = pipeline
    pending = make_state(p.requirement, p.artifact, approved=None, sandbox_passed=True)
    p.runner.run.return_value = pending

    with pytest.raises(WebhookSignatureError):
        asyncio.run(p.receive(p.body + b"\n", p.signature))

    run = asyncio.run(p.receive(p.body, p.signature))
    assert run is not None
    assert run.binding.pull_request_number == 7
    assert run.binding.commit_sha == HEAD_SHA

    assert asyncio.run(p.receive(p.body, p.signature)) is None
    p.runner.run.assert_awaited_once_with(p.requirement)

    check = GitHubCheckRunService(p.client).create(run)
    builder = GitHubCommitBuilder(p.client)

    with pytest.raises(HumanApprovalGateError):
        builder.build(run, check)
    p.repo.create_git_tree.assert_not_called()

    reviewed = BoundWorkflowRun(
        binding=run.binding,
        state={
            **pending,
            "human_approved": True,
            "current_stage": "completed",
            "workflow_status": "completed",
        },
    )
    generated = builder.build(reviewed, check)
    assert generated.created is False

    merge_sha = ApprovedAutoMerge(p.client, p.config).merge(reviewed, check, generated)

    assert merge_sha == MERGE_SHA
    p.repo.create_check_run.assert_called_once_with(
        name="Foundry / Governance",
        head_sha=HEAD_SHA,
        external_id=str(p.requirement.request_id),
        status="queued",
    )
    p.remote.edit.assert_called_once_with(status="completed", conclusion="success")
    p.pr.merge.assert_called_once_with(sha=HEAD_SHA, merge_method="merge")


def test_failed_sandbox_blocks_publication_even_with_approval(pipeline):
    p = pipeline
    p.runner.run.return_value = make_state(
        p.requirement, p.artifact, approved=True, sandbox_passed=False
    )
    run = asyncio.run(p.receive(p.body, p.signature))
    check = GitHubCheckRunService(p.client).create(run)

    with pytest.raises(SandboxGateError, match="pytest=failed"):
        GitHubCommitBuilder(p.client).build(run, check)

    p.repo.create_git_tree.assert_not_called()
    p.remote.edit.assert_not_called()
    p.pr.merge.assert_not_called()