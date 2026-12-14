import re

from foundry.schemas.formal_specification import (
    FormalConstraint,
    FormalSpecification
)


class ConstraintSemanticValidator:

    VARIABLE_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

    RESERVED_SYMBOLS = frozenset({
        "true", "false", "and", "or", "not", "xor",
        "ite", "div", "mod", "abs", "distinct",
        "forall", "exists", "let", "match", "as",
        "Int", "Bool", "Real", "Array", "String",
        "BitVec", "to_real", "to_int", "is_int", "_"
    })

    @classmethod
    def validate(cls, specification: FormalSpecification) -> None:

        if specification.solver != "z3":
            raise ValueError("Unsupported solver")

        if specification.logic_theory != "QF_LIA":
            raise ValueError("Unsupported logic theory")

        for constraint in specification.constraints:
            cls.validate_constraint(constraint)

    @classmethod
    def validate_constraint(cls, constraint: FormalConstraint) -> None:
        for variable in constraint.variables:
            cls.validate_variable(variable)

    @classmethod
    def validate_variable(cls, variable: str) -> None:

        if not cls.VARIABLE_PATTERN.fullmatch(variable):
            raise ValueError(
                f"Invalid variable name: {variable}"
            )

        if variable in cls.RESERVED_SYMBOLS:
            raise ValueError(
                f"Reserved symbol used as variable: {variable}"
            )