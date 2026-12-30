import pytest
import z3

from foundry.agents.constraint_compiler import ConstraintCompiler
from foundry.schemas.formal_specification import (
    FormalConstraint,
    ConstraintType
)


def create_constraint(
    expression: str,
    variables: list[str]
) -> FormalConstraint:

    return FormalConstraint(
        constraint_id="INV-001",
        description="Validate the mathematical system constraint.",
        expression=expression,
        constraint_type=ConstraintType.INVARIANT,
        variables=variables
    )


def test_compile_expression():
    constraint = create_constraint(
        "(>= balance 0)",
        ["balance"]
    )

    expression = ConstraintCompiler.compile(constraint)

    assert z3.is_bool(expression)

    solver = z3.Solver()
    solver.add(expression)
    solver.add(z3.Int("balance") == -10)

    assert solver.check() == z3.unsat


def test_compile_negative_integer_literal():
    constraint = create_constraint(
        "(>= balance -1000000)",
        ["balance"]
    )

    expression = ConstraintCompiler.compile(constraint)

    solver = z3.Solver()
    solver.add(expression)
    solver.add(z3.Int("balance") == -1000000)

    assert solver.check() == z3.sat


def test_compound_expression():
    constraint = create_constraint(
        "(and (> amount 0) (<= amount balance))",
        ["amount", "balance"]
    )

    expression = ConstraintCompiler.compile(constraint)

    solver = z3.Solver()
    solver.add(expression)

    assert solver.check() == z3.sat


def test_linear_multiplication():
    constraint = create_constraint(
        "(>= (* 2 balance) 100)",
        ["balance"]
    )

    assert z3.is_bool(
        ConstraintCompiler.compile(constraint)
    )


def test_nonlinear_arithmetic():
    constraint = create_constraint(
        "(> (* x y) 10)",
        ["x", "y"]
    )

    with pytest.raises(ValueError, match="Nonlinear arithmetic"):
        ConstraintCompiler.compile(constraint)


def test_undeclared_variable():
    constraint = create_constraint(
        "(>= amount balance)",
        ["amount"]
    )

    with pytest.raises(ValueError, match="Unsupported token"):
        ConstraintCompiler.compile(constraint)


def test_unused_variable():
    constraint = create_constraint(
        "(>= balance 0)",
        ["balance", "amount"]
    )

    with pytest.raises(ValueError, match="Unused variables"):
        ConstraintCompiler.compile(constraint)


def test_unbalanced_expression():
    constraint = create_constraint(
        "(>= balance 0",
        ["balance"]
    )

    with pytest.raises(ValueError, match="Unbalanced parentheses"):
        ConstraintCompiler.compile(constraint)


def test_non_boolean_expression():
    constraint = create_constraint(
        "(+ balance 10)",
        ["balance"]
    )

    with pytest.raises(ValueError):
        ConstraintCompiler.compile(constraint)


def test_solver_command_injection():
    constraint = create_constraint(
        "(>= balance 0) (check-sat)",
        ["balance"]
    )

    with pytest.raises(ValueError, match="Expected a single expression"):
        ConstraintCompiler.compile(constraint)


def test_unsupported_operator():
    constraint = create_constraint(
        "(> (div balance 2) 0)",
        ["balance"]
    )

    with pytest.raises(ValueError, match="Unsupported token"):
        ConstraintCompiler.compile(constraint)