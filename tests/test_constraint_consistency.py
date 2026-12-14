from uuid import uuid4

import pytest

from foundry.agents.constraint_consistency import (
    ConstraintConsistencyAnalyzer
)
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.verification_report import SolverStatus


def create_constraint(
    constraint_id: str,
    expression: str
) -> FormalConstraint:

    return FormalConstraint(
        constraint_id=constraint_id,
        description="Validate account balance constraints.",
        expression=expression,
        constraint_type=ConstraintType.INVARIANT,
        variables=["balance"]
    )


@pytest.fixture
def analyzer():
    return ConstraintConsistencyAnalyzer()


def test_satisfiable_constraint(analyzer):
    constraint = create_constraint(
        "INV-001",
        "(>= balance 0)"
    )

    assert analyzer.check_constraint(constraint) == SolverStatus.SAT


def test_unsatisfiable_constraint(analyzer):
    constraint = create_constraint(
        "INV-001",
        "(and (> balance 100) (< balance 50))"
    )

    assert analyzer.check_constraint(constraint) == SolverStatus.UNSAT


def test_consistent_group(analyzer):
    constraints = [
        create_constraint("INV-001", "(>= balance 0)"),
        create_constraint("INV-002", "(<= balance 1000)")
    ]

    assert analyzer.check_group(constraints) == SolverStatus.SAT


def test_conflicting_group(analyzer):
    constraints = [
        create_constraint("INV-001", "(> balance 100)"),
        create_constraint("INV-002", "(< balance 50)")
    ]

    assert analyzer.check_group(constraints) == SolverStatus.UNSAT


def test_specification_analysis(analyzer):
    specification = FormalSpecification(
        task_id=uuid4(),
        constraints=[
            create_constraint("INV-001", "(>= balance 0)"),
            create_constraint(
                "INV-002",
                "(and (> balance 100) (< balance 50))"
            )
        ]
    )

    assert analyzer.analyze(specification) == {
        "INV-001": SolverStatus.SAT,
        "INV-002": SolverStatus.UNSAT
    }


def test_empty_constraint_group(analyzer):
    with pytest.raises(ValueError, match="cannot be empty"):
        analyzer.check_group([])


def test_invalid_timeout():
    with pytest.raises(ValueError, match="must be positive"):
        ConstraintConsistencyAnalyzer(timeout_ms=0)