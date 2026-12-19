from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import z3

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofCheckResult,
    ProofStatus
)

from foundry.agents.proof_obligation_builder import (
    ProofObligationBuilder
)

from foundry.schemas.formal_specification import (
    FormalConstraint,
    FormalSpecification,
    ConstraintType
)

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty,
    VerificationPlan
)

from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)


@pytest.fixture
def engine():
    return Z3VerificationEngine()


@pytest.fixture
def obligation_factory():

    def create(
        source="def calculate(x):\n    return x + 1\n",
        precondition="(>= x 0)",
        postcondition="(>= result 0)",
        postcondition_variables=None
    ):

        specification = FormalSpecification(
            task_id=uuid4(),
            constraints=[
                FormalConstraint(
                    constraint_id="PRE_001",
                    description="Define valid input domain.",
                    expression=precondition,
                    constraint_type=ConstraintType.PRECONDITION,
                    variables=["x"]
                ),
                FormalConstraint(
                    constraint_id="POST_001",
                    description="Define expected output property.",
                    expression=postcondition,
                    constraint_type=ConstraintType.POSTCONDITION,
                    variables=(
                        postcondition_variables
                        if postcondition_variables is not None
                        else ["result"]
                    )
                )
            ]
        )

        target = VerificationTarget(
            module_name="calculator",
            file_path="calculator.py",
            function_name="calculate",
            parameters=["x"]
        )

        plan = VerificationPlan(
            specification_id=specification.specification_id,
            properties=[
                VerificationProperty(
                    target=target,
                    constraint_id="POST_001",
                    precondition_ids=["PRE_001"]
                )
            ]
        )

        artifacts = [
            ModuleCodeArtifact(
                task_id=uuid4(),
                module_name="calculator",
                files=[
                    GeneratedFile(
                        file_path="calculator.py",
                        content=source
                    )
                ]
            )
        ]

        return ProofObligationBuilder().build(
            specification,
            plan,
            artifacts
        )[0]

    return create


def test_proven_property(
    engine,
    obligation_factory
):
    obligation = obligation_factory()

    result = engine.verify(obligation)

    assert isinstance(result, ProofCheckResult)
    assert result.status == ProofStatus.PROVEN
    assert result.feasibility_status == "sat"
    assert result.counterexample_status == "unsat"
    assert result.is_proven
    assert not result.has_counterexample
    assert result.model is None


def test_disproven_property(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source="def calculate(x):\n    return x - 10\n"
    )

    result = engine.verify(obligation)

    assert result.status == ProofStatus.DISPROVEN
    assert result.feasibility_status == "sat"
    assert result.counterexample_status == "sat"
    assert not result.is_proven
    assert result.has_counterexample
    assert result.model is not None


def test_counterexample_satisfies_assumptions(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source="def calculate(x):\n    return x - 10\n"
    )

    result = engine.verify(obligation)

    assert z3.is_true(
        result.model.eval(
            obligation.assumptions,
            model_completion=True
        )
    )


def test_counterexample_satisfies_implementation(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source="def calculate(x):\n    return x - 10\n"
    )

    result = engine.verify(obligation)

    assert z3.is_true(
        result.model.eval(
            obligation.implementation_relation,
            model_completion=True
        )
    )


def test_counterexample_violates_postcondition(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source="def calculate(x):\n    return x - 10\n"
    )

    result = engine.verify(obligation)

    assert z3.is_false(
        result.model.eval(
            obligation.postcondition,
            model_completion=True
        )
    )


def test_conditional_implementation(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source=(
            "def calculate(x):\n"
            "    if x < 0:\n"
            "        return -x\n"
            "    return x\n"
        ),
        precondition="(= x x)"
    )

    result = engine.verify(obligation)

    assert result.status == ProofStatus.PROVEN


def test_exact_postcondition(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        source="def calculate(x):\n    return x * 2\n",
        postcondition="(= result (* 2 x))",
        postcondition_variables=["result", "x"]
    )

    result = engine.verify(obligation)

    assert result.status == ProofStatus.PROVEN


def test_infeasible_assumptions(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        precondition="(and (> x 10) (< x 0))"
    )

    result = engine.verify(obligation)

    assert result.status == ProofStatus.INFEASIBLE
    assert result.feasibility_status == "unsat"
    assert result.counterexample_status is None
    assert result.model is None
    assert not result.is_proven


def test_vacuous_proof_rejected(
    engine,
    obligation_factory
):
    obligation = obligation_factory(
        precondition="(and (> x 0) (< x 0))",
        postcondition="(= result 999)"
    )

    result = engine.verify(obligation)

    assert result.status != ProofStatus.PROVEN


def test_unknown_feasibility(
    engine,
    obligation_factory,
    monkeypatch
):
    solver = Mock()
    solver.check.return_value = z3.unknown
    solver.reason_unknown.return_value = "timeout"

    monkeypatch.setattr(
        engine,
        "create_solver",
        lambda: solver
    )

    result = engine.verify(
        obligation_factory()
    )

    assert result.status == ProofStatus.UNKNOWN
    assert result.feasibility_status == "unknown"
    assert result.counterexample_status is None
    assert result.reason == "Feasibility check: timeout"
    assert not result.is_proven

    assert solver.check.call_count == 1

    solver.model.assert_not_called()


def test_unknown_counterexample(
    engine,
    obligation_factory,
    monkeypatch
):
    solver = Mock()

    solver.check.side_effect = [
        z3.sat,
        z3.unknown
    ]

    solver.reason_unknown.return_value = "timeout"

    monkeypatch.setattr(
        engine,
        "create_solver",
        lambda: solver
    )

    result = engine.verify(
        obligation_factory()
    )

    assert result.status == ProofStatus.UNKNOWN
    assert result.feasibility_status == "sat"
    assert result.counterexample_status == "unknown"
    assert result.reason == "Counterexample check: timeout"
    assert result.model is None

    solver.model.assert_not_called()


def test_infeasible_skips_counterexample_check(
    engine,
    obligation_factory,
    monkeypatch
):
    solver = Mock()
    solver.check.return_value = z3.unsat

    monkeypatch.setattr(
        engine,
        "create_solver",
        lambda: solver
    )

    result = engine.verify(
        obligation_factory()
    )

    assert result.status == ProofStatus.INFEASIBLE
    assert solver.check.call_count == 1
    assert solver.add.call_count == 1


def test_result_identity(
    engine,
    obligation_factory
):
    obligation = obligation_factory()

    result = engine.verify(obligation)

    assert result.specification_id == obligation.specification_id
    assert result.plan_id == obligation.plan_id
    assert result.property_id == obligation.property_id
    assert result.constraint_id == obligation.constraint_id


def test_execution_time(
    engine,
    obligation_factory
):
    result = engine.verify(
        obligation_factory()
    )

    assert result.execution_time_ms >= 0


def test_verify_all(
    engine,
    obligation_factory
):
    first = obligation_factory()

    second = replace(
        first,
        property=first.property.model_copy(
            deep=True,
            update={"property_id": uuid4()}
        ),
        postcondition=first.result_symbol < 0
    )

    results = engine.verify_all(
        [first, second]
    )

    assert len(results) == 2

    assert results[0].status == ProofStatus.PROVEN
    assert results[1].status == ProofStatus.DISPROVEN


def test_verify_all_preserves_order(
    engine,
    obligation_factory
):
    first = obligation_factory()

    second = replace(
        first,
        property=first.property.model_copy(
            deep=True,
            update={"property_id": uuid4()}
        )
    )

    results = engine.verify_all(
        [second, first]
    )

    assert [
        result.property_id
        for result in results
    ] == [
        second.property_id,
        first.property_id
    ]


def test_duplicate_obligation(
    engine,
    obligation_factory
):
    obligation = obligation_factory()

    with pytest.raises(
        ValueError,
        match="Duplicate proof obligation"
    ):
        engine.verify_all(
            [obligation, obligation]
        )


def test_mixed_specification_identities(
    engine,
    obligation_factory
):
    first = obligation_factory()

    second = replace(
        first,
        specification_id=uuid4()
    )

    with pytest.raises(
        ValueError,
        match="Mixed specification identities"
    ):
        engine.verify_all(
            [first, second]
        )


def test_mixed_plan_identities(
    engine,
    obligation_factory
):
    first = obligation_factory()

    second = replace(
        first,
        plan_id=uuid4()
    )

    with pytest.raises(
        ValueError,
        match="Mixed verification plan identities"
    ):
        engine.verify_all(
            [first, second]
        )


def test_empty_obligations(engine):
    with pytest.raises(
        ValueError,
        match="At least one proof obligation"
    ):
        engine.verify_all([])


def test_solver_isolation(
    engine,
    obligation_factory
):
    first = obligation_factory()

    second = obligation_factory(
        source="def calculate(x):\n    return x - 100\n"
    )

    first_result = engine.verify(first)
    second_result = engine.verify(second)
    repeated_result = engine.verify(first)

    assert first_result.status == ProofStatus.PROVEN
    assert second_result.status == ProofStatus.DISPROVEN
    assert repeated_result.status == ProofStatus.PROVEN


@pytest.mark.parametrize(
    "timeout",
    [0, -1, -100]
)
def test_invalid_timeout(timeout):
    with pytest.raises(
        ValueError,
        match="Solver timeout must be positive"
    ):
        Z3VerificationEngine(
            timeout_ms=timeout
        )


def test_fresh_solver_instance(engine):
    first = engine.create_solver()
    second = engine.create_solver()

    first.add(z3.BoolVal(False))

    assert first.check() == z3.unsat
    assert second.check() == z3.sat
