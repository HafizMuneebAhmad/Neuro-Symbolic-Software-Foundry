from uuid import uuid4

import pytest

from foundry.graph.verification_route import VerificationRouter
from foundry.schemas.verification_report import VerificationReport


@pytest.mark.parametrize(
    ("status", "solver_status", "evidence", "expected_route"),
    [
        ("proven", "unsat", {"proof_certificate": "test-certificate"}, "success"),
        (
            "counterexample_found",
            "sat",
            {"counterexamples": [{"constraint_id": "non_negative_balance"}]},
            "repair",
        ),
        ("unknown", "unknown", {}, "failed"),
        ("error", "unknown", {"error_message": "Verifier failed"}, "failed"),
    ],
)
def test_selects_route_from_current_report(status, solver_status, evidence, expected_route):
    report = VerificationReport(
        task_id=uuid4(),
        status=status,
        solver_status=solver_status,
        properties_checked=1,
        properties_passed=int(status == "proven"),
        execution_time_ms=1.0,
        **evidence,
    )

    assert VerificationRouter.select(report) == expected_route