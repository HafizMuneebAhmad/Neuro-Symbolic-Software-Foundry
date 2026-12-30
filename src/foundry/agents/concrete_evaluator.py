import ast
import operator

from foundry.agents.symbolic_translator import (
    SymbolicTranslator
)

from foundry.schemas.verification_property import (
    VerificationTarget
)


class ConcreteEvaluationError(ValueError):
    pass


class ConcreteEvaluator:

    ARITHMETIC_OPERATORS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul
    }

    COMPARISON_OPERATORS = {
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Gt: operator.gt,
        ast.GtE: operator.ge
    }

    def __init__(self):
        self.translator = SymbolicTranslator()

    def prepare(
        self,
        source: str,
        target: VerificationTarget
    ) -> ast.FunctionDef:

        tree = self.translator.parse_source(source)

        function = self.translator.resolve_function(
            tree,
            target.function_name
        )

        parameters = self.translator.validate_signature(
            function
        )

        if parameters != target.parameters:
            raise ConcreteEvaluationError(
                "Function signature mismatch."
            )

        return function

    def evaluate(
        self,
        function: ast.FunctionDef,
        inputs: dict[str, int]
    ) -> int:

        parameters = self.translator.validate_signature(
            function
        )

        if set(parameters) != set(inputs):
            raise ConcreteEvaluationError(
                "Input parameter mismatch."
            )

        if any(type(value) is not int for value in inputs.values()):
            raise ConcreteEvaluationError(
                "Only integer inputs are supported."
            )

        # Interpret the supported AST subset without exec/eval.

        result = self.evaluate_block(
            function.body,
            dict(inputs)
        )

        return self.require_integer(result)

    def evaluate_block(
        self,
        statements: list[ast.stmt],
        environment: dict[str, int | bool]
    ) -> int | None:

        for index, statement in enumerate(statements):

            if isinstance(statement, ast.Return):

                if statement.value is None:
                    raise ConcreteEvaluationError(
                        "Empty return statement."
                    )

                return self.require_integer(
                    self.evaluate_expression(
                        statement.value,
                        environment
                    )
                )

            if isinstance(statement, ast.Assign):

                if (
                    len(statement.targets) != 1
                    or not isinstance(
                        statement.targets[0], ast.Name
                    )
                ):
                    raise ConcreteEvaluationError(
                        "Unsupported assignment."
                    )

                environment[statement.targets[0].id] = (
                    self.evaluate_expression(
                        statement.value,
                        environment
                    )
                )

                continue

            if isinstance(statement, ast.If):

                condition = self.require_boolean(
                    self.evaluate_expression(
                        statement.test,
                        environment
                    )
                )

                branch = (
                    statement.body
                    if condition
                    else statement.orelse
                )

                result = self.evaluate_block(
                    branch,
                    environment
                )

                if result is not None:
                    return result

                continue

            if isinstance(statement, ast.Raise):
                exception = statement.exc
                if (
                    isinstance(exception, ast.Call)
                    and isinstance(exception.func, ast.Name)
                    and exception.func.id == 'ValueError'
                    and len(exception.args) <= 1
                    and not exception.keywords
                    and all(isinstance(arg, ast.Constant) and isinstance(arg.value, str) for arg in exception.args)
                ):
                    raise ConcreteEvaluationError('Generated function raised ValueError for this input.')
                raise ConcreteEvaluationError('Unsupported exception statement.')

            if isinstance(statement, ast.Pass):
                continue

            if (
                index == 0
                and self.translator.is_docstring(statement)
            ):
                continue

            raise ConcreteEvaluationError(
                f"Unsupported statement: "
                f"{type(statement).__name__}"
            )

        return None

    def evaluate_expression(
        self,
        expression: ast.expr,
        environment: dict[str, int | bool]
    ) -> int | bool:

        if isinstance(expression, ast.Constant):

            if type(expression.value) not in {int, bool}:
                raise ConcreteEvaluationError(
                    "Unsupported constant."
                )

            return expression.value

        if isinstance(expression, ast.Name):

            if expression.id not in environment:
                raise ConcreteEvaluationError(
                    f"Undefined variable: {expression.id}"
                )

            return environment[expression.id]

        if (
            isinstance(expression, ast.Call)
            and isinstance(expression.func, ast.Name)
            and expression.func.id == 'abs'
            and 'abs' not in environment
            and len(expression.args) == 1
            and not expression.keywords
        ):
            value = self.require_integer(self.evaluate_expression(expression.args[0], environment))
            return abs(value)

        if isinstance(expression, ast.BinOp):

            operation = self.ARITHMETIC_OPERATORS.get(
                type(expression.op)
            )

            if operation is None:
                raise ConcreteEvaluationError(
                    "Unsupported arithmetic operator."
                )

            left = self.require_integer(
                self.evaluate_expression(
                    expression.left,
                    environment
                )
            )

            right = self.require_integer(
                self.evaluate_expression(
                    expression.right,
                    environment
                )
            )

            return operation(left, right)

        if isinstance(expression, ast.UnaryOp):

            operand = self.evaluate_expression(
                expression.operand,
                environment
            )

            if isinstance(expression.op, ast.USub):
                return -self.require_integer(operand)

            if isinstance(expression.op, ast.UAdd):
                return self.require_integer(operand)

            if isinstance(expression.op, ast.Not):
                return not self.require_boolean(operand)

        if isinstance(expression, ast.Compare):
            return self.evaluate_comparison(
                expression,
                environment
            )

        if isinstance(expression, ast.BoolOp):

            values = (
                self.require_boolean(
                    self.evaluate_expression(
                        value,
                        environment
                    )
                )
                for value in expression.values
            )

            if isinstance(expression.op, ast.And):
                return all(values)

            if isinstance(expression.op, ast.Or):
                return any(values)

        if isinstance(expression, ast.IfExp):

            condition = self.require_boolean(
                self.evaluate_expression(
                    expression.test,
                    environment
                )
            )

            selected = (
                expression.body
                if condition
                else expression.orelse
            )

            return self.evaluate_expression(
                selected,
                environment
            )

        raise ConcreteEvaluationError(
            f"Unsupported expression: "
            f"{type(expression).__name__}"
        )

    def evaluate_comparison(
        self,
        expression: ast.Compare,
        environment: dict[str, int | bool]
    ) -> bool:

        left = self.require_integer(
            self.evaluate_expression(
                expression.left,
                environment
            )
        )

        for comparison, comparator in zip(
            expression.ops,
            expression.comparators
        ):

            operation = self.COMPARISON_OPERATORS.get(
                type(comparison)
            )

            if operation is None:
                raise ConcreteEvaluationError(
                    "Unsupported comparison."
                )

            right = self.require_integer(
                self.evaluate_expression(
                    comparator,
                    environment
                )
            )

            if not operation(left, right):
                return False

            left = right

        return True

    @staticmethod
    def require_integer(value) -> int:
        if type(value) is not int:
            raise ConcreteEvaluationError(
                "Expected integer value."
            )

        return value

    @staticmethod
    def require_boolean(value) -> bool:
        if type(value) is not bool:
            raise ConcreteEvaluationError(
                "Expected Boolean value."
            )

        return value
