from dataclasses import replace
from unittest.mock import Mock, call
from uuid import uuid4

import pytest
import z3

from foundry.agents.retrying_verification_engine import (
    RetryingVerificationEngine
)

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofStatus
)

from foundry.agents.proof_evidence import (
    ProofCertificateBuilder
)

from foundry.agents.verifier_agent import VerifierAgent

from foundry.core.verification_failure_handler import (
    VerificationFailureHandler
)

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus
)

from test_proof_evidence import make_obligation


@pytest.fixture
def obligation():
    return make_obligation()


@pytest.fixture
def proven_result(obligation):

    return Z3VerificationEngine().verify(
        obligation
    )


@pytest.fixture
def unknown_result(proven_result):

    return replace(
        proven_result,
        status=ProofStatus.UNKNOWN,
        feasibility_status="sat",
        counterexample_status="unknown",
        reason="Counterexample check: timeout"
    )


def make_retry_engine(
    *results,
    **kwargs
):

    factory = Mock()

    engines = []

    for result in results:

        engine = Mock(
            spec=Z3VerificationEngine
        )

        engine.verify.return_value = result

        engines.append(engine)

    factory.side_effect = engines

    retry_engine = RetryingVerificationEngine(
        engine_factory=factory,
        **kwargs
    )

    return retry_engine, factory


def test_proven_result_no_retry(
    obligation,
    proven_result
):

    engine, factory = make_retry_engine(
        proven_result
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.PROVEN
    assert result.solver_attempts == 1
    assert result.attempt_timeouts_ms == (5000,)

    factory.assert_called_once_with(5000)


def test_unknown_then_proven(
    obligation,
    unknown_result,
    proven_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        proven_result
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.PROVEN

    assert result.solver_attempts == 2

    assert result.attempt_timeouts_ms == (
        5000,
        10000
    )

    assert factory.call_args_list == [
        call(5000),
        call(10000)
    ]


def test_retry_exhaustion(
    obligation,
    unknown_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        unknown_result,
        unknown_result
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.UNKNOWN
    assert result.solver_attempts == 3

    assert result.attempt_timeouts_ms == (
        5000,
        10000,
        20000
    )

    assert factory.call_count == 3

    assert "inconclusive after 3" in result.reason


def test_counterexample_no_retry():

    obligation = make_obligation(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )

    disproven_result = Z3VerificationEngine().verify(
        obligation
    )

    engine, factory = make_retry_engine(
        disproven_result
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.DISPROVEN
    assert result.solver_attempts == 1
    assert result.model is not None

    factory.assert_called_once()


def test_infeasible_assumptions_no_retry(
    obligation
):

    obligation = replace(
        obligation,
        assumptions=z3.BoolVal(False)
    )

    infeasible_result = Z3VerificationEngine().verify(
        obligation
    )

    engine, factory = make_retry_engine(
        infeasible_result
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.INFEASIBLE
    assert result.solver_attempts == 1

    factory.assert_called_once()


def test_timeout_cap(
    obligation,
    unknown_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        unknown_result,
        timeout_ms=5000,
        max_timeout_ms=6000
    )

    result = engine.verify(
        obligation
    )

    assert result.attempt_timeouts_ms == (
        5000,
        6000
    )

    assert factory.call_count == 2


def test_zero_retries(
    obligation,
    unknown_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        max_retries=0
    )

    result = engine.verify(
        obligation
    )

    assert result.status == ProofStatus.UNKNOWN
    assert result.solver_attempts == 1

    factory.assert_called_once()


def test_custom_backoff(
    obligation,
    unknown_result,
    proven_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        proven_result,
        timeout_ms=1000,
        backoff_factor=3
    )

    result = engine.verify(
        obligation
    )

    assert result.attempt_timeouts_ms == (
        1000,
        3000
    )


def test_result_identity_preserved(
    obligation,
    unknown_result,
    proven_result
):

    engine, _ = make_retry_engine(
        unknown_result,
        proven_result
    )

    result = engine.verify(
        obligation
    )

    assert result.property_id == obligation.property_id

    assert result.specification_id == (
        obligation.specification_id
    )

    assert result.plan_id == obligation.plan_id


def test_verify_all_uses_retry(
    obligation,
    unknown_result,
    proven_result
):

    engine, _ = make_retry_engine(
        unknown_result,
        proven_result
    )

    results = engine.verify_all(
        [obligation]
    )

    assert len(results) == 1
    assert results[0].solver_attempts == 2
    assert results[0].is_proven


def test_certificate_replay_with_retry(
    obligation,
    unknown_result,
    proven_result
):

    engine, factory = make_retry_engine(
        unknown_result,
        proven_result
    )

    certificate_builder = ProofCertificateBuilder(
        engine
    )

    certificate = certificate_builder.build(
        obligation,
        proven_result
    )

    assert certificate.counterexample_status == "unsat"
    assert factory.call_count == 2


def test_invalid_retry_count():

    with pytest.raises(
        ValueError,
        match="Maximum retries cannot be negative"
    ):

        RetryingVerificationEngine(
            max_retries=-1
        )


def test_invalid_maximum_timeout():

    with pytest.raises(
        ValueError,
        match="Maximum timeout cannot be below"
    ):

        RetryingVerificationEngine(
            timeout_ms=5000,
            max_timeout_ms=1000
        )


def test_invalid_backoff():

    with pytest.raises(
        ValueError,
        match="Backoff factor must be at least two"
    ):

        RetryingVerificationEngine(
            backoff_factor=1
        )


def test_counterexample_failure_reason():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.COUNTEREXAMPLE_FOUND,
        solver_status=SolverStatus.SAT,
        properties_checked=1,
        properties_passed=0,
        execution_time_ms=10,
        counterexamples=[
            {
                "constraint_id": "POST_001",
                "inputs": {"x": 0},
                "actual_result": -1
            }
        ]
    )

    reason = VerificationFailureHandler.build_reason(
        report
    )

    assert "counterexample_found" in reason
    assert "POST_001" in reason
    assert "Code revision required" in reason


def test_unknown_failure_reason():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.UNKNOWN,
        solver_status=SolverStatus.UNKNOWN,
        properties_checked=1,
        properties_passed=0,
        execution_time_ms=10
    )

    reason = VerificationFailureHandler.build_reason(
        report
    )

    assert "inconclusive" in reason


def test_error_failure_reason():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.ERROR,
        solver_status=SolverStatus.UNKNOWN,
        properties_checked=1,
        properties_passed=0,
        execution_time_ms=10,
        error_message="Infeasible assumptions."
    )

    reason = VerificationFailureHandler.build_reason(
        report
    )

    assert "Infeasible assumptions" in reason


def test_proven_report_not_failure():

    report = VerificationReport(
        task_id=uuid4(),
        status=VerificationStatus.PROVEN,
        solver_status=SolverStatus.UNSAT,
        properties_checked=1,
        properties_passed=1,
        execution_time_ms=10,
        proof_certificate="certificate"
    )

    with pytest.raises(
        ValueError,
        match="Proven report cannot be treated as a failure"
    ):

        VerificationFailureHandler.build_reason(
            report
        )
