from uuid import uuid4

import pytest

from foundry.core.verification_failure_classifier import (
    VerificationFailureClassifier,
)
from foundry.schemas.verification_report import VerificationReport


@pytest.mark.parametrize(
    ("status", "solver_status", "details", "expected"),
    [
        ("proven", "unsat", {"proof_certificate": "test-certificate"}, None),
        (
            "counterexample_found",
            "sat",
            {"counterexamples": [{"constraint_id": "balance_non_negative"}]},
            "counterexample",
        ),
        ("unknown", "unknown", {}, "inconclusive"),
        ("error", "unknown", {"error_message": "Verifier failed"}, "verifier_error"),
    ],
)
def test_classifies_verification_report(status, solver_status, details, expected):
    report = VerificationReport(
        task_id=uuid4(),
        status=status,
        solver_status=solver_status,
        properties_checked=1,
        properties_passed=int(status == "proven"),
        execution_time_ms=1.0,
        **details,
    )

    assert VerificationFailureClassifier.classify(report) == expected