import asyncio
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest

from foundry.agents.registry import AgentRegistry
from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.agents.security_auditor_task_factory import SecurityAuditorTaskFactory
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.router import AgentRouter
from foundry.graph.security_audit_report_synchronizer import (
    SecurityAuditReportSynchronizer,
)
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.security_audit_report import SecurityAuditReport, SecurityAuditStatus


@pytest.mark.parametrize("outcome", ["passed", "blocked", "invalid"])
def test_run_security_audit(outcome):
    app = Mock(spec=FoundryOrchestrator)
    app.registry = AgentRegistry()
    app.router = AgentRouter(app.registry)
    app.state_manager = Mock()

    task = AgentTask(
        assigned_to=AgentRole.SECURITY_AUDITOR,
        description="Audit verified source code.",
        input_data={},
    )
    executed = {"workflow_status": WorkflowStatus.RUNNING}
    app.run_tasks = AsyncMock(return_value=executed)

    record = Mock(
        task_id=task.task_id,
        agent=AgentRole.SECURITY_AUDITOR,
        status=AgentResultStatus.SUCCESS,
        output_data={"security_audit_report": {"report_id": str(uuid4())}},
    )
    audited = {**executed, "agent_results": {str(uuid4()): record}}

    with (
        patch.object(SecurityAuditorTaskFactory, "create", return_value=task),
        patch.object(SecurityAuditReportSynchronizer, "synchronize") as sync,
        patch.object(SecurityAuditReport, "model_validate") as parse,
        patch.object(StateTransaction, "apply_batch") as commit,
    ):
        if outcome == "invalid":
            sync.side_effect = ValueError("Audit findings differ.")
        else:
            sync.return_value = audited
            parse.return_value = Mock(
                status=SecurityAuditStatus(outcome),
                report_id=uuid4(),
            )

        final = asyncio.run(FoundryOrchestrator.run_security_audit(app, executed))

    # The registry started empty. Step 9.15 must register the auditor itself.
    auditor = app.registry.get(AgentRole.SECURITY_AUDITOR)
    assert isinstance(auditor, SecurityAuditorAgent)
    sync.assert_called_once_with(executed, task.task_id, auditor.engine)

    if outcome == "passed":
        manager = app.state_manager
        manager.transition_stage.assert_called_once_with(
            audited, WorkflowStage.HUMAN_REVIEW
        )
        manager.transition_status.assert_called_once_with(
            audited, WorkflowStatus.WAITING_FOR_APPROVAL
        )
        commit.assert_called_once_with(
            audited,
            [manager.transition_stage.return_value, manager.transition_status.return_value],
        )
        assert final is commit.return_value

    elif outcome == "blocked":
        commit.assert_not_called()
        app.fail_workflow.assert_called_once_with(
            audited,
            f"Security audit blocked. Review report {parse.return_value.report_id}.",
        )
        assert final is app.fail_workflow.return_value

    else:
        parse.assert_not_called()
        commit.assert_not_called()
        app.fail_workflow.assert_called_once_with(
            executed, "Security audit report validation failed (ValueError)."
        )
        assert final is app.fail_workflow.return_value