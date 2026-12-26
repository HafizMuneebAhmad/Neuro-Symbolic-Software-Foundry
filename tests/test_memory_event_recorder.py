from datetime import datetime, timezone
from uuid import uuid4

from foundry.graph.workflow import WorkflowStage
from foundry.memory.event_recorder import MemoryEventRecorder
from foundry.memory.short_term import ShortTermBuildMemory
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.proof_evidence import CounterexampleEvidence
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


def test_failure_and_repair_replay_preserve_source_identity():
    request_id = uuid4()
    artifact_id = uuid4()
    failed_task_id = uuid4()
    event_id = uuid4()
    occurred_at = datetime.now(timezone.utc)
    memory = ShortTermBuildMemory(request_id)
    recorder = MemoryEventRecorder(memory)

    repair_task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Repair the balance module.",
        input_data={
            "repair_context": {
                "attempt": {
                    "attempt_number": 1,
                    "parent_artifact_id": artifact_id,
                    "feedback": [{
                        "source": "verification",
                        "source_task_id": failed_task_id,
                        "check_name": "balance_post",
                        "message": "Balance must be non-negative.",
                    }],
                }
            }
        },
    )

    for _ in range(2):
        recorder.record_failure(
            request_id=request_id,
            event_id=event_id,
            occurred_at=occurred_at,
            stage=WorkflowStage.VERIFICATION,
            reason="Balance postcondition failed.",
            task_id=failed_task_id,
        )
        recorder.record_repair(request_id, repair_task)

    failure, repair = memory.records()
    assert (failure.kind, failure.task_id, failure.created_at) == (
        "failure", failed_task_id, occurred_at
    )
    assert (repair.kind, repair.task_id, repair.artifact_id) == (
        "repair", repair_task.task_id, artifact_id
    )


def test_two_counterexamples_from_one_report_survive_replay():
    request_id = uuid4()
    memory = ShortTermBuildMemory(request_id)
    recorder = MemoryEventRecorder(memory)
    plan = VerificationPlan(
        specification_id=uuid4(),
        properties=[
            {
                "constraint_id": constraint,
                "target": {
                    "module_name": "balance",
                    "file_path": "balance.py",
                    "function_name": "balance",
                    "parameters": ["x"],
                },
            }
            for constraint in ("balance_min", "balance_max")
        ],
    )
    evidence = [
        CounterexampleEvidence(
            specification_id=plan.specification_id,
            plan_id=plan.plan_id,
            property_id=prop.property_id,
            constraint_id=prop.constraint_id,
            inputs={"x": value},
            actual_result=value,
        ).model_dump(mode="json")
        for prop, value in zip(plan.properties, (-1, 101), strict=True)
    ]
    report = VerificationReport(
        task_id=uuid4(),
        status="counterexample_found",
        solver_status="sat",
        counterexamples=evidence,
        properties_checked=2,
        properties_passed=0,
        execution_time_ms=1.0,
    )

    recorder.record_counterexamples(request_id, report, plan)
    recorder.record_counterexamples(request_id, report, plan)

    first, second = memory.records(kind="counterexample")
    assert first.record_id != second.record_id
    assert first.task_id == second.task_id == report.task_id
    assert "balance_min" in first.summary
    assert "balance_max" in second.summary