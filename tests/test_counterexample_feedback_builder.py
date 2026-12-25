from uuid import uuid4

import pytest

from foundry.core.counterexample_feedback_builder import CounterexampleFeedbackBuilder
from foundry.schemas.proof_evidence import CounterexampleEvidence
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


@pytest.fixture
def counterexample_case():
    plan = VerificationPlan(
        specification_id=uuid4(),
        properties=[
            {
                "constraint_id": "result_non_negative",
                "target": {
                    "module_name": "balance",
                    "file_path": "src/balance.py",
                    "function_name": "balance",
                    "parameters": ["amount"],
                },
            }
        ],
    )
    prop = plan.properties[0]
    evidence = CounterexampleEvidence(
        specification_id=plan.specification_id,
        plan_id=plan.plan_id,
        property_id=prop.property_id,
        constraint_id=prop.constraint_id,
        inputs={"amount": -3},
        actual_result=-3,
    )
    report = VerificationReport(
        task_id=uuid4(),
        status="counterexample_found",
        solver_status="sat",
        counterexamples=[evidence.model_dump(mode="json")],
        properties_checked=1,
        properties_passed=0,
        execution_time_ms=1.0,
    )
    return report, plan


def test_builds_feedback_for_the_violated_property(counterexample_case):
    report, plan = counterexample_case

    item, = CounterexampleFeedbackBuilder.build(report, plan)

    assert item.source == "verification"
    assert item.source_task_id == report.task_id
    assert item.check_name == "result_non_negative"
    assert item.file_path == "src/balance.py"
    assert item.message == (
        'balance with inputs {"amount": -3} returned -3, '
        "violating postcondition result_non_negative."
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("plan_id", str(uuid4())),
        ("specification_id", str(uuid4())),
        ("property_id", str(uuid4())),
        ("constraint_id", "different_constraint"),
    ],
)
def test_rejects_mismatched_evidence(counterexample_case, field, value):
    report, plan = counterexample_case
    report.counterexamples[0][field] = value

    with pytest.raises(ValueError, match="Counterexample"):
        CounterexampleFeedbackBuilder.build(report, plan)