
import pytest

from uuid import uuid4
from pydantic import ValidationError

from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint,
    ConstraintType
)


def create_constraint(constraint_id, expression, kind):

    return FormalConstraint(
        constraint_id=constraint_id,
        description="Validate account balance",
        expression=expression,
        constraint_type=kind,
        variables=["balance"]
    )


def test_valid_specification():

    specification = FormalSpecification(
        task_id=uuid4(),
        constraints=[
            create_constraint(
                "C01", "balance >= 0",
                ConstraintType.INVARIANT
            ),
            create_constraint(
                "C02", "balance <= 10000",
                ConstraintType.POSTCONDITION
            )
        ]
    )

    assert len(specification.constraints) == 2
    assert specification.solver == "z3"


def test_empty_constraints_rejected():

    with pytest.raises(ValidationError):

        FormalSpecification(
            task_id=uuid4(),
            constraints=[]
        )


def test_duplicate_constraint_ids():

    with pytest.raises(ValidationError):

        FormalSpecification(
            task_id=uuid4(),
            constraints=[
                create_constraint(
                    "C01", "balance >= 0",
                    ConstraintType.INVARIANT
                ),
                create_constraint(
                    "C01", "balance <= 10000",
                    ConstraintType.POSTCONDITION
                )
            ]
        )


def test_duplicate_variables_rejected():

    with pytest.raises(ValidationError):

        FormalConstraint(
            constraint_id="C01",
            description="Validate account balance",
            expression="balance >= 0",
            constraint_type=ConstraintType.INVARIANT,
            variables=["balance", "balance"]
        )


def test_empty_expression_rejected():

    with pytest.raises(ValidationError):

        create_constraint(
            "C01", "   ",
            ConstraintType.INVARIANT
        )
