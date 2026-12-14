from uuid import uuid4

import pytest

from foundry.agents.formal_specification_validator import (
    FormalSpecificationOutputValidator
)
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.verification_report import SolverStatus


def create_specification(
    expression: str,
    variables: list[str]
) -> FormalSpecification:

    return FormalSpecification(
        task_id=uuid4(),
        constraints=[
            FormalConstraint(
                constraint_id="INV-001",
                description="Validate mathematical account constraints.",
                expression=expression,
                constraint_type=ConstraintType.INVARIANT,
                variables=variables
            )
        ]
    )


@pytest.fixture
def validator():
    return FormalSpecificationOutputValidator()


def test_valid_output(validator):
    specification = create_specification(
        "(>= balance 0)",
        ["balance"]
    )

    assert validator.validate(specification) == {
        "INV-001": "sat"
    }


def test_unsatisfiable_output(validator):
    specification = create_specification(
        "(and (> balance 100) (< balance 50))",
        ["balance"]
    )

    with pytest.raises(
        ValueError,
        match="Constraint consistency check failed"
    ):
        validator.validate(specification)


def test_invalid_expression(validator):
    specification = create_specification(
        "(>= balance 0",
        ["balance"]
    )

    with pytest.raises(ValueError, match="Unbalanced parentheses"):
        validator.validate(specification)


def test_nonlinear_output(validator):
    specification = create_specification(
        "(> (* x y) 100)",
        ["x", "y"]
    )

    with pytest.raises(ValueError, match="Nonlinear arithmetic"):
        validator.validate(specification)


def test_unknown_solver_result(validator, monkeypatch):
    specification = create_specification(
        "(>= balance 0)",
        ["balance"]
    )

    monkeypatch.setattr(
        validator.analyzer,
        "check_constraint",
        lambda constraint: SolverStatus.UNKNOWN
    )

    with pytest.raises(
        ValueError,
        match="Constraint consistency check failed"
    ):
        validator.validate(specification)


def test_specification_immutability(validator):
    specification = create_specification(
        "(>= balance 0)",
        ["balance"]
    )

    original = specification.model_copy(deep=True)

    validator.validate(specification)

    assert specification == original