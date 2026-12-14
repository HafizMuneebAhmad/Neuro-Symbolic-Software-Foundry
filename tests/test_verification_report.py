
import pytest

from uuid import uuid4
from pydantic import ValidationError

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus
)


def test_proven_report():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.PROVEN,
        solver_status=SolverStatus.UNSAT,
        proof_certificate="proof_hash_001",
        properties_checked=5,
        properties_passed=5,
        execution_time_ms=120
    )

    assert report.status == VerificationStatus.PROVEN


def test_counterexample_report():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.COUNTEREXAMPLE_FOUND,
        solver_status=SolverStatus.SAT,
        counterexamples=[{"x": -1}],
        properties_checked=5,
        properties_passed=3,
        execution_time_ms=90
    )

    assert len(report.counterexamples) == 1


def test_proven_requires_certificate():

    with pytest.raises(ValidationError):

        VerificationReport(
            task_id=uuid4(),
            status=VerificationStatus.PROVEN,
            solver_status=SolverStatus.UNSAT,
            properties_checked=3,
            properties_passed=3,
            execution_time_ms=100
        )


def test_passed_cannot_exceed_checked():

    with pytest.raises(ValidationError):

        VerificationReport(
            task_id=uuid4(),
            status=VerificationStatus.UNKNOWN,
            solver_status=SolverStatus.UNKNOWN,
            properties_checked=2,
            properties_passed=3,
            execution_time_ms=100
        )


def test_error_requires_message():

    with pytest.raises(ValidationError):

        VerificationReport(
            task_id=uuid4(),
            status=VerificationStatus.ERROR,
            solver_status=SolverStatus.UNKNOWN,
            properties_checked=0,
            properties_passed=0,
            execution_time_ms=100
        )
