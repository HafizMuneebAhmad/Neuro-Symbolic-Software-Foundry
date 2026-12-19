from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import z3

from foundry.agents.proof_evidence import (
    CounterexampleExtractor,
    ProofCertificateBuilder,
    ProofEvidenceValidator,
    ProofEvidenceError
)

from foundry.agents.symbolic_translator import SymbolicTranslator

from foundry.agents.proof_obligation_builder import ProofObligation

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofStatus
)

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty
)

from foundry.schemas.proof_evidence import (
    CounterexampleEvidence,
    ProofCertificate
)


@pytest.fixture
def engine():
    return Z3VerificationEngine()


@pytest.fixture
def certificate_builder(engine):
    return ProofCertificateBuilder(engine)


def make_obligation(
    source="def calculate(x):\n    return x + 1\n"
):

    target = VerificationTarget(
        module_name="calculator",
        file_path="calculator.py",
        function_name="calculate",
        parameters=["x"]
    )

    prop = VerificationProperty(
        target=target,
        constraint_id="POST_001",
        precondition_ids=["PRE_001"]
    )

    symbolic_function = SymbolicTranslator().translate(
        source,
        target
    )

    x = symbolic_function.parameters["x"]
    result = z3.Int("result")

    return ProofObligation(
        specification_id=uuid4(),
        plan_id=uuid4(),
        property=prop,
        symbolic_function=symbolic_function,
        assumptions=x >= 0,
        implementation_relation=(
            result == symbolic_function.result
        ),
        postcondition=result >= 0,
        result_symbol=result
    )


@pytest.fixture
def proven_obligation():
    return make_obligation()


@pytest.fixture
def disproven_obligation():
    return make_obligation(
        source="def calculate(x):\n    return x - 1\n"
    )


def test_extract_counterexample(
    engine,
    disproven_obligation
):
    result = engine.verify(
        disproven_obligation
    )

    evidence = CounterexampleExtractor.extract(
        disproven_obligation,
        result
    )

    assert isinstance(
        evidence,
        CounterexampleEvidence
    )

    assert evidence.inputs == {"x": 0}
    assert evidence.actual_result == -1

    assert evidence.assumptions_satisfied
    assert evidence.implementation_satisfied
    assert not evidence.postcondition_satisfied


def test_counterexample_identity(
    engine,
    disproven_obligation
):
    result = engine.verify(
        disproven_obligation
    )

    evidence = CounterexampleExtractor.extract(
        disproven_obligation,
        result
    )

    assert evidence.specification_id == result.specification_id
    assert evidence.plan_id == result.plan_id
    assert evidence.property_id == result.property_id
    assert evidence.constraint_id == result.constraint_id


def test_reject_proven_counterexample(
    engine,
    proven_obligation
):
    result = engine.verify(
        proven_obligation
    )

    with pytest.raises(
        ProofEvidenceError,
        match="Disproven property is required"
    ):
        CounterexampleExtractor.extract(
            proven_obligation,
            result
        )


def test_missing_counterexample_model(
    engine,
    disproven_obligation
):
    result = replace(
        engine.verify(disproven_obligation),
        model=None
    )

    with pytest.raises(
        ProofEvidenceError,
        match="Counterexample model is missing"
    ):
        CounterexampleExtractor.extract(
            disproven_obligation,
            result
        )


def test_invalid_counterexample_parameters(
    disproven_obligation
):
    with pytest.raises(
        ProofEvidenceError,
        match="Counterexample parameter mismatch"
    ):
        CounterexampleExtractor.validate_counterexample(
            disproven_obligation,
            inputs={"unknown": 0},
            actual_result=-1
        )


def test_counterexample_violates_assumptions(
    disproven_obligation
):
    with pytest.raises(
        ProofEvidenceError,
        match="violates proof assumptions"
    ):
        CounterexampleExtractor.validate_counterexample(
            disproven_obligation,
            inputs={"x": -2},
            actual_result=-3
        )


def test_counterexample_violates_implementation(
    disproven_obligation
):
    with pytest.raises(
        ProofEvidenceError,
        match="violates implementation relation"
    ):
        CounterexampleExtractor.validate_counterexample(
            disproven_obligation,
            inputs={"x": 0},
            actual_result=-100
        )


def test_counterexample_satisfies_postcondition(
    disproven_obligation
):
    with pytest.raises(
        ProofEvidenceError,
        match="does not violate postcondition"
    ):
        CounterexampleExtractor.validate_counterexample(
            disproven_obligation,
            inputs={"x": 10},
            actual_result=9
        )


@pytest.mark.parametrize(
    "identity_field",
    [
        "specification_id",
        "plan_id",
        "property_id"
    ]
)
def test_result_identity_mismatch(
    engine,
    proven_obligation,
    identity_field
):
    result = replace(
        engine.verify(proven_obligation),
        **{identity_field: uuid4()}
    )

    with pytest.raises(
        ProofEvidenceError,
        match="Proof result identity mismatch"
    ):
        ProofEvidenceValidator.validate_identity(
            proven_obligation,
            result
        )


def test_build_certificate(
    engine,
    certificate_builder,
    proven_obligation
):
    result = engine.verify(
        proven_obligation
    )

    certificate = certificate_builder.build(
        proven_obligation,
        result
    )

    assert isinstance(
        certificate,
        ProofCertificate
    )

    assert certificate.solver == "z3"
    assert certificate.theory == "QF_LIA"
    assert certificate.feasibility_status == "sat"
    assert certificate.counterexample_status == "unsat"

    assert len(certificate.digest) == 64


def test_certificate_replay(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    assert certificate_builder.verify(
        certificate,
        proven_obligation
    )


def test_certificate_queries(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    feasibility_solver = z3.SolverFor("QF_LIA")

    feasibility_solver.from_string(
        certificate.feasibility_query
    )

    counterexample_solver = z3.SolverFor("QF_LIA")

    counterexample_solver.from_string(
        certificate.counterexample_query
    )

    assert feasibility_solver.check() == z3.sat
    assert counterexample_solver.check() == z3.unsat


def test_certificate_digest_is_deterministic(
    engine,
    certificate_builder,
    proven_obligation
):
    result = engine.verify(
        proven_obligation
    )

    first = certificate_builder.build(
        proven_obligation,
        result
    )

    second = certificate_builder.build(
        proven_obligation,
        result
    )

    assert first.digest == second.digest
    assert first == second


def test_certificate_digest_tampering(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    tampered = certificate.model_copy(
        update={"digest": "0" * 64}
    )

    assert not certificate_builder.verify(
        tampered,
        proven_obligation
    )


def test_certificate_query_tampering(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    tampered = certificate.model_copy(
        update={
            "counterexample_query": "(assert false)"
        }
    )

    assert not certificate_builder.verify(
        tampered,
        proven_obligation
    )


def test_recomputed_digest_cannot_replace_query(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    tampered = certificate.model_copy(
        update={
            "counterexample_query": "(assert false)"
        }
    )

    payload = tampered.model_dump(
        mode="json",
        exclude={"digest"}
    )

    tampered.digest = (
        certificate_builder.compute_digest(payload)
    )

    assert not certificate_builder.verify(
        tampered,
        proven_obligation
    )


def test_certificate_bound_to_obligation(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    modified = replace(
        proven_obligation,
        postcondition=(
            proven_obligation.result_symbol < 0
        )
    )

    assert not certificate_builder.verify(
        certificate,
        modified
    )


def test_reject_disproven_certificate(
    engine,
    certificate_builder,
    disproven_obligation
):
    result = engine.verify(
        disproven_obligation
    )

    with pytest.raises(
        ProofEvidenceError,
        match="A proven property is required"
    ):
        certificate_builder.build(
            disproven_obligation,
            result
        )


def test_reject_fabricated_proof(
    engine,
    certificate_builder,
    disproven_obligation
):
    fabricated = replace(
        engine.verify(disproven_obligation),
        status=ProofStatus.PROVEN,
        feasibility_status="sat",
        counterexample_status="unsat",
        model=None
    )

    with pytest.raises(
        ProofEvidenceError,
        match="Proof certificate replay failed"
    ):
        certificate_builder.build(
            disproven_obligation,
            fabricated
        )


def test_unknown_replay_rejected(
    engine,
    certificate_builder,
    proven_obligation
):
    result = engine.verify(
        proven_obligation
    )

    certificate = certificate_builder.build(
        proven_obligation,
        result
    )

    mocked_engine = Mock(
        spec=Z3VerificationEngine
    )

    mocked_engine.verify.return_value = replace(
        result,
        status=ProofStatus.UNKNOWN,
        counterexample_status="unknown",
        reason="timeout"
    )

    replay_builder = ProofCertificateBuilder(
        mocked_engine
    )

    assert not replay_builder.verify(
        certificate,
        proven_obligation
    )


def test_certificate_serialization(
    engine,
    certificate_builder,
    proven_obligation
):
    certificate = certificate_builder.build(
        proven_obligation,
        engine.verify(proven_obligation)
    )

    restored = ProofCertificate.model_validate_json(
        certificate.model_dump_json()
    )

    assert restored == certificate

    assert certificate_builder.verify(
        restored,
        proven_obligation
    )


def test_counterexample_serialization(
    engine,
    disproven_obligation
):
    evidence = CounterexampleExtractor.extract(
        disproven_obligation,
        engine.verify(disproven_obligation)
    )

    restored = CounterexampleEvidence.model_validate_json(
        evidence.model_dump_json()
    )

    assert restored == evidence
