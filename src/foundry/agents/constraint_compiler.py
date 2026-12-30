import re

import z3

from foundry.agents.constraint_validator import (
    ConstraintSemanticValidator
)
from foundry.schemas.formal_specification import FormalConstraint


class ConstraintCompiler:

    ALLOWED_OPERATORS = frozenset({
        "+", "-", "*",
        "=", "distinct", ">", "<", ">=", "<=",
        "and", "or", "not", "xor", "=>", "ite",
        "true", "false"
    })

    MAX_EXPRESSION_LENGTH = 10000
    MAX_TOKENS = 1024
    MAX_DEPTH = 64

    @classmethod
    def validate_expression(cls, constraint: FormalConstraint) -> None:
        expression = constraint.expression

        if len(expression) > cls.MAX_EXPRESSION_LENGTH:
            raise ValueError("Expression length exceeded")

        tokens = re.findall(r"\(|\)|[^\s()]+", expression)

        if not tokens or len(tokens) > cls.MAX_TOKENS:
            raise ValueError("Invalid expression token count")

        declared = set(constraint.variables)
        used: set[str] = set()
        depth = 0

        for index, token in enumerate(tokens):

            if token == "(":
                depth += 1

            elif token == ")":
                depth -= 1

            elif token in declared:
                used.add(token)

            elif token in cls.ALLOWED_OPERATORS:
                pass

            elif re.fullmatch(r"-?(?:0|[1-9][0-9]*)", token):
                pass

            else:
                raise ValueError(f"Unsupported token: {token}")

            if depth < 0 or depth > cls.MAX_DEPTH:
                raise ValueError("Invalid expression nesting")

            if depth == 0 and index < len(tokens) - 1:
                raise ValueError("Expected a single expression")

        if depth != 0:
            raise ValueError("Unbalanced parentheses")

        if declared != used:
            raise ValueError(
                f"Unused variables: {sorted(declared - used)}"
            )

    @staticmethod
    def validate_linearity(expression: z3.ExprRef) -> None:
        stack = [expression]

        while stack:
            node = stack.pop()

            if z3.is_app_of(node, z3.Z3_OP_MUL):
                symbolic_terms = sum(
                    not z3.is_int_value(child)
                    and not (
                        z3.is_app_of(child, z3.Z3_OP_UMINUS)
                        and z3.is_int_value(child.arg(0))
                    )
                    for child in node.children()
                )

                if symbolic_terms > 1:
                    raise ValueError("Nonlinear arithmetic detected")

            stack.extend(node.children())

    @classmethod
    def compile(cls, constraint: FormalConstraint) -> z3.BoolRef:
        ConstraintSemanticValidator.validate_constraint(constraint)

        cls.validate_expression(constraint)

        declarations = {
            variable: z3.Int(variable)
            for variable in constraint.variables
        }

        try:
            assertions = z3.parse_smt2_string(
                f"(assert {constraint.expression})",
                decls=declarations
            )

        except z3.Z3Exception as error:
            raise ValueError(
                f"Invalid SMT-LIB expression: {error}"
            ) from error

        if len(assertions) != 1:
            raise ValueError("Expected exactly one assertion")

        expression = assertions[0]

        if not z3.is_bool(expression):
            raise ValueError("Constraint must be Boolean")

        cls.validate_linearity(expression)

        return expression