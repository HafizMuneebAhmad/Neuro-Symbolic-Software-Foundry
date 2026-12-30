import ast
from dataclasses import dataclass

import z3

from foundry.schemas.verification_property import VerificationTarget


class SymbolicTranslationError(ValueError):
    pass


@dataclass(frozen=True)
class SymbolicFunction:
    target: VerificationTarget
    parameters: dict[str, z3.ArithRef]
    result: z3.ArithRef


class SymbolicTranslator:

    # Supported subset:
    # Pure integer functions, local assignments,
    # linear arithmetic, comparisons and conditional branches.
    # Generated source is never executed.

    def __init__(
        self,
        max_ast_nodes: int = 1000,
        max_steps: int = 256
    ):
        if max_ast_nodes < 1 or max_steps < 1:
            raise ValueError("Translation limits must be positive.")

        self.max_ast_nodes = max_ast_nodes
        self.max_steps = max_steps

    def translate(
        self,
        source: str,
        target: VerificationTarget,
        *,
        assumptions: z3.BoolRef | None = None,
    ) -> SymbolicFunction:

        tree = self.parse_source(source)
        function = self.resolve_function(
            tree,
            target.function_name
        )

        parameter_names = self.validate_signature(function)

        if parameter_names != target.parameters:
            raise SymbolicTranslationError(
                "Function parameter signature mismatch."
            )

        parameters = {
            name: z3.Int(name)
            for name in parameter_names
        }

        remaining_steps = [self.max_steps]

        result = self.translate_block(
            function.body,
            dict(parameters),
            remaining_steps,
            assumptions=assumptions,
            path_condition=z3.BoolVal(True),
        )

        return SymbolicFunction(
            target=target.model_copy(deep=True),
            parameters=parameters,
            result=z3.simplify(result)
        )

    def parse_source(self, source: str) -> ast.Module:
        try:
            tree = ast.parse(source)
            compile(tree, "<symbolic>", "exec")

        except (SyntaxError, ValueError, RecursionError) as exc:
            raise SymbolicTranslationError(
                f"Invalid Python source: {exc}"
            ) from exc

        if sum(1 for _ in ast.walk(tree)) > self.max_ast_nodes:
            raise SymbolicTranslationError(
                "Maximum AST node limit exceeded."
            )

        return tree

    def resolve_function(
        self,
        tree: ast.Module,
        function_name: str
    ) -> ast.FunctionDef:

        functions = {}

        for index, node in enumerate(tree.body):

            if index == 0 and self.is_docstring(node):
                continue

            if not isinstance(node, ast.FunctionDef):
                raise SymbolicTranslationError(
                    "Unsupported module-level statement."
                )

            self.validate_signature(node)

            if node.name in functions:
                raise SymbolicTranslationError(
                    f"Duplicate function definition: {node.name}"
                )

            functions[node.name] = node

        if 'abs' in functions and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == 'abs' for node in ast.walk(tree)
        ):
            raise SymbolicTranslationError('Shadowed abs calls are unsupported.')

        if function_name not in functions:
            raise SymbolicTranslationError(
                f"Function not found: {function_name}"
            )

        return functions[function_name]

    @staticmethod
    def is_docstring(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )

    @staticmethod
    def validate_annotation(annotation: ast.AST | None) -> None:
        if annotation is None:
            return

        if not (
            isinstance(annotation, ast.Name)
            and annotation.id == "int"
        ):
            raise SymbolicTranslationError(
                "Only integer annotations are supported."
            )

    @classmethod
    def validate_signature(
        cls,
        function: ast.FunctionDef
    ) -> list[str]:

        arguments = function.args

        if function.decorator_list:
            raise SymbolicTranslationError(
                "Decorated functions are unsupported."
            )

        if getattr(function, "type_params", []):
            raise SymbolicTranslationError(
                "Generic functions are unsupported."
            )

        if (
            arguments.vararg is not None
            or arguments.kwarg is not None
            or arguments.kwonlyargs
            or arguments.defaults
        ):
            raise SymbolicTranslationError(
                "Unsupported function signature."
            )

        parameters = [
            *arguments.posonlyargs,
            *arguments.args
        ]

        for parameter in parameters:
            cls.validate_annotation(parameter.annotation)

        cls.validate_annotation(function.returns)

        names = [parameter.arg for parameter in parameters]

        if "result" in names:
            raise SymbolicTranslationError(
                "Reserved parameter name: result"
            )

        return names

    @staticmethod
    def consume_step(remaining_steps: list[int]) -> None:
        remaining_steps[0] -= 1

        if remaining_steps[0] < 0:
            raise SymbolicTranslationError(
                "Symbolic execution limit exceeded."
            )

    def translate_block(
        self,
        statements: list[ast.stmt],
        environment: dict[str, z3.ExprRef],
        remaining_steps: list[int],
        *,
        assumptions: z3.BoolRef | None = None,
        path_condition: z3.BoolRef | None = None,
    ) -> z3.ArithRef:

        environment = dict(environment)

        for index, statement in enumerate(statements):

            self.consume_step(remaining_steps)

            if isinstance(statement, ast.Return):

                if statement.value is None:
                    raise SymbolicTranslationError(
                        "Empty return statement."
                    )

                value = self.translate_expression(
                    statement.value,
                    environment
                )

                return self.require_integer(value)

            if isinstance(statement, ast.Assign):

                if (
                    len(statement.targets) != 1
                    or not isinstance(
                        statement.targets[0], ast.Name
                    )
                ):
                    raise SymbolicTranslationError(
                        "Unsupported assignment target."
                    )

                variable = statement.targets[0].id

                environment[variable] = (
                    self.translate_expression(
                        statement.value,
                        environment
                    )
                )

                continue

            if isinstance(statement, ast.If):

                condition = self.require_boolean(
                    self.translate_expression(
                        statement.test,
                        environment
                    )
                )

                remaining = statements[index + 1:]

                true_result = self.translate_block(
                    statement.body + remaining,
                    dict(environment),
                    remaining_steps,
                    assumptions=assumptions,
                    path_condition=z3.And(path_condition if path_condition is not None else z3.BoolVal(True), condition),
                )

                false_result = self.translate_block(
                    statement.orelse + remaining,
                    dict(environment),
                    remaining_steps,
                    assumptions=assumptions,
                    path_condition=z3.And(path_condition if path_condition is not None else z3.BoolVal(True), z3.Not(condition)),
                )

                return z3.If(
                    condition,
                    true_result,
                    false_result
                )

            if isinstance(statement, ast.Raise):
                # Model only literal ValueError guards. Never execute exception constructors.
                exception = statement.exc
                if (
                    assumptions is not None and statement.cause is None
                    and isinstance(exception, ast.Call)
                    and isinstance(exception.func, ast.Name)
                    and exception.func.id == 'ValueError'
                    and not exception.keywords
                    and len(exception.args) <= 1
                    and all(isinstance(arg, ast.Constant) and isinstance(arg.value, str) for arg in exception.args)
                ):
                    solver = z3.SolverFor('QF_LIA')
                    solver.set(timeout=1000)
                    solver.add(assumptions, path_condition if path_condition is not None else z3.BoolVal(True))
                    if solver.check() == z3.unsat:
                        # This value is irrelevant outside the supported input domain.
                        return z3.IntVal(0)
                raise SymbolicTranslationError('Unsupported reachable exception under the verification preconditions.')

            if isinstance(statement, ast.Pass):
                continue

            if index == 0 and self.is_docstring(statement):
                continue

            raise SymbolicTranslationError(
                f"Unsupported statement: "
                f"{type(statement).__name__}"
            )

        raise SymbolicTranslationError(
            "Execution path has no explicit return."
        )

    def translate_expression(
        self,
        expression: ast.expr,
        environment: dict[str, z3.ExprRef]
    ) -> z3.ExprRef:

        if isinstance(expression, ast.Constant):

            if type(expression.value) is bool:
                return z3.BoolVal(expression.value)

            if type(expression.value) is int:
                return z3.IntVal(expression.value)

            raise SymbolicTranslationError(
                "Unsupported constant type."
            )

        if isinstance(expression, ast.Name):

            if expression.id not in environment:
                raise SymbolicTranslationError(
                    f"Undefined symbolic variable: {expression.id}"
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
            value = self.require_integer(self.translate_expression(expression.args[0], environment))
            return z3.If(value >= 0, value, -value)

        if isinstance(expression, ast.BinOp):
            return self.translate_binary(
                expression,
                environment
            )

        if isinstance(expression, ast.UnaryOp):
            return self.translate_unary(
                expression,
                environment
            )

        if isinstance(expression, ast.Compare):
            return self.translate_comparison(
                expression,
                environment
            )

        if isinstance(expression, ast.BoolOp):
            return self.translate_boolean(
                expression,
                environment
            )

        if isinstance(expression, ast.IfExp):

            condition = self.require_boolean(
                self.translate_expression(
                    expression.test,
                    environment
                )
            )

            true_value = self.translate_expression(
                expression.body,
                environment
            )

            false_value = self.translate_expression(
                expression.orelse,
                environment
            )

            if true_value.sort() != false_value.sort():
                raise SymbolicTranslationError(
                    "Conditional expression sort mismatch."
                )

            return z3.If(
                condition,
                true_value,
                false_value
            )

        raise SymbolicTranslationError(
            f"Unsupported expression: "
            f"{type(expression).__name__}"
        )

    def translate_binary(
        self,
        expression: ast.BinOp,
        environment: dict[str, z3.ExprRef]
    ) -> z3.ArithRef:

        left = self.require_integer(
            self.translate_expression(
                expression.left,
                environment
            )
        )

        right = self.require_integer(
            self.translate_expression(
                expression.right,
                environment
            )
        )

        operator = expression.op

        if isinstance(operator, ast.Add):
            return left + right

        if isinstance(operator, ast.Sub):
            return left - right

        if isinstance(operator, ast.Mult):
            return left * right

        raise SymbolicTranslationError(
            f"Unsupported arithmetic operator: "
            f"{type(operator).__name__}"
        )

    def translate_unary(
        self,
        expression: ast.UnaryOp,
        environment: dict[str, z3.ExprRef]
    ) -> z3.ExprRef:

        operand = self.translate_expression(
            expression.operand,
            environment
        )

        if isinstance(expression.op, ast.USub):
            return -self.require_integer(operand)

        if isinstance(expression.op, ast.UAdd):
            return self.require_integer(operand)

        if isinstance(expression.op, ast.Not):
            return z3.Not(self.require_boolean(operand))

        raise SymbolicTranslationError(
            "Unsupported unary operator."
        )

    def translate_comparison(
        self,
        expression: ast.Compare,
        environment: dict[str, z3.ExprRef]
    ) -> z3.BoolRef:

        left = self.require_integer(
            self.translate_expression(
                expression.left,
                environment
            )
        )

        conditions = []

        for operator, comparator in zip(
            expression.ops,
            expression.comparators
        ):

            right = self.require_integer(
                self.translate_expression(
                    comparator,
                    environment
                )
            )

            conditions.append(
                self.compare(left, right, operator)
            )

            left = right

        return z3.And(*conditions)

    @staticmethod
    def compare(
        left: z3.ArithRef,
        right: z3.ArithRef,
        operator: ast.cmpop
    ) -> z3.BoolRef:

        if isinstance(operator, ast.Eq):
            return left == right

        if isinstance(operator, ast.NotEq):
            return left != right

        if isinstance(operator, ast.Lt):
            return left < right

        if isinstance(operator, ast.LtE):
            return left <= right

        if isinstance(operator, ast.Gt):
            return left > right

        if isinstance(operator, ast.GtE):
            return left >= right

        raise SymbolicTranslationError(
            "Unsupported comparison operator."
        )

    def translate_boolean(
        self,
        expression: ast.BoolOp,
        environment: dict[str, z3.ExprRef]
    ) -> z3.BoolRef:

        operands = [
            self.require_boolean(
                self.translate_expression(
                    value,
                    environment
                )
            )
            for value in expression.values
        ]

        if isinstance(expression.op, ast.And):
            return z3.And(*operands)

        if isinstance(expression.op, ast.Or):
            return z3.Or(*operands)

        raise SymbolicTranslationError(
            "Unsupported boolean operator."
        )

    @staticmethod
    def require_integer(
        expression: z3.ExprRef
    ) -> z3.ArithRef:

        if not z3.is_int(expression):
            raise SymbolicTranslationError(
                "Expected symbolic integer expression."
            )

        return expression

    @staticmethod
    def require_boolean(
        expression: z3.ExprRef
    ) -> z3.BoolRef:

        if not z3.is_bool(expression):
            raise SymbolicTranslationError(
                "Expected symbolic boolean expression."
            )

        return expression
