from uuid import uuid4

import pytest

from foundry.agents.constraint_validator import (
    ConstraintSemanticValidator
)
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)


@pytest.fixture
def specification():
    return FormalSpecification(
        task_id=uuid4(),
        constraints=[
            FormalConstraint(
                constraint_id="INV-001",
                description="Account balance must remain non-negative.",
                expression="(>= account_balance 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["account_balance"]
            ),
            FormalConstraint(
                constraint_id="PRE-001",
                description="Transaction amount must be positive.",
                expression="(> amount 0)",
                constraint_type=ConstraintType.PRECONDITION,
                variables=["amount"]
            )
        ]
    )


def test_valid_specification(specification):
    ConstraintSemanticValidator.validate(specification)


@pytest.mark.parametrize(
    "variable",
    [
        "account_balance",
        "balance2",
        "transaction_amount",
        "_internal"
    ]
)
def test_valid_variables(variable):
    ConstraintSemanticValidator.validate_variable(variable)


@pytest.mark.parametrize(
    "variable",
    [
        "2balance",
        "account-balance",
        "bad variable",
        "balance)",
        ""
    ]
)
def test_invalid_variables(variable):
    with pytest.raises(ValueError, match="Invalid variable name"):
        ConstraintSemanticValidator.validate_variable(variable)


@pytest.mark.parametrize(
    "variable",
    ["and", "true", "Int", "forall", "div", "ite"]
)
def test_reserved_symbols(variable):
    with pytest.raises(ValueError, match="Reserved symbol"):
        ConstraintSemanticValidator.validate_variable(variable)


def test_unsupported_solver(specification):
    specification.solver = "unknown_solver"

    with pytest.raises(ValueError, match="Unsupported solver"):
        ConstraintSemanticValidator.validate(specification)


def test_unsupported_logic_theory(specification):
    specification.logic_theory = "QF_NIA"

    with pytest.raises(ValueError, match="Unsupported logic theory"):
        ConstraintSemanticValidator.validate(specification)


def test_invalid_constraint_variable(specification):
    specification.constraints[1].variables = ["invalid-variable"]

    with pytest.raises(ValueError, match="Invalid variable name"):
        ConstraintSemanticValidator.validate(specification)


def test_specification_immutability(specification):
    original = specification.model_copy(deep=True)

    ConstraintSemanticValidator.validate(specification)

    assert specification == original