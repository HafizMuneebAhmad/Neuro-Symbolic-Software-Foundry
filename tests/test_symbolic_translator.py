from textwrap import dedent

import pytest
import z3

from foundry.agents.symbolic_translator import (
    SymbolicTranslator,
    SymbolicFunction,
    SymbolicTranslationError
)

from foundry.schemas.verification_property import (
    VerificationTarget
)


@pytest.fixture
def translator():
    return SymbolicTranslator()


def make_target(parameters=None):
    return VerificationTarget(
        module_name="calculator",
        file_path="calculator.py",
        function_name="calculate",
        parameters=parameters if parameters is not None else ["x", "y"]
    )


def assert_equivalent(actual, expected):
    solver = z3.SolverFor("QF_LIA")
    solver.add(actual != expected)

    assert solver.check() == z3.unsat


def test_linear_arithmetic(translator):
    source = """
    def calculate(x, y):
        return 2 * x + y - 5
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    assert isinstance(function, SymbolicFunction)

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        2 * x + y - 5
    )


def test_integer_multiplication(translator):
    function = translator.translate('def calculate(x, y):\n    return x * y\n', make_target())
    x = function.parameters['x']
    y = function.parameters['y']
    assert_equivalent(function.result, x * y)


def test_local_assignments(translator):
    source = """
    def calculate(x, y):
        total = x + y
        adjusted = total * 3
        return adjusted - 10
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        (x + y) * 3 - 10
    )


def test_parameter_reassignment(translator):
    source = """
    def calculate(x, y):
        x = x + 5
        return x + y
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        x + y + 5
    )


def test_conditional_return(translator):
    source = """
    def calculate(x, y):
        if x > y:
            return x
        else:
            return y
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        z3.If(x > y, x, y)
    )


def test_branch_assignments(translator):
    source = """
    def calculate(x):
        if x >= 0:
            value = x
        else:
            value = -x

        return value + 1
    """

    function = translator.translate(
        dedent(source),
        make_target(["x"])
    )

    x = function.parameters["x"]

    assert_equivalent(
        function.result,
        z3.If(x >= 0, x, -x) + 1
    )


def test_early_return(translator):
    source = """
    def calculate(x):
        if x < 0:
            return 0

        return x
    """

    function = translator.translate(
        dedent(source),
        make_target(["x"])
    )

    x = function.parameters["x"]

    assert_equivalent(
        function.result,
        z3.If(x < 0, 0, x)
    )


def test_nested_conditions(translator):
    source = """
    def calculate(x, y):
        if x >= 0:
            if y >= 0:
                return x + y
            return x - y

        return -x
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    expected = z3.If(
        x >= 0,
        z3.If(y >= 0, x + y, x - y),
        -x
    )

    assert_equivalent(function.result, expected)


def test_boolean_conditions(translator):
    source = """
    def calculate(x, y):
        if x >= 0 and y >= 0:
            return x + y

        return 0
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        z3.If(
            z3.And(x >= 0, y >= 0),
            x + y,
            0
        )
    )


def test_boolean_assignment(translator):
    source = """
    def calculate(x):
        valid = x >= 0

        if not valid:
            return 0

        return x
    """

    function = translator.translate(
        dedent(source),
        make_target(["x"])
    )

    x = function.parameters["x"]

    assert_equivalent(
        function.result,
        z3.If(x < 0, 0, x)
    )


def test_chained_comparison(translator):
    source = """
    def calculate(x):
        if 0 <= x <= 100:
            return x
        return 0
    """

    function = translator.translate(
        dedent(source),
        make_target(["x"])
    )

    x = function.parameters["x"]

    assert_equivalent(
        function.result,
        z3.If(
            z3.And(x >= 0, x <= 100),
            x,
            0
        )
    )


def test_conditional_expression(translator):
    source = """
    def calculate(x, y):
        return x if x >= y else y
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    x = function.parameters["x"]
    y = function.parameters["y"]

    assert_equivalent(
        function.result,
        z3.If(x >= y, x, y)
    )


def test_integer_annotations(translator):
    source = """
    def calculate(x: int, y: int) -> int:
        return x + y
    """

    function = translator.translate(
        dedent(source),
        make_target()
    )

    assert z3.is_int(function.result)


def test_constant_function(translator):
    source = """
    def calculate():
        return 42
    """

    function = translator.translate(
        dedent(source),
        make_target([])
    )

    assert function.parameters == {}
    assert function.result.as_long() == 42


def test_constant_multiplication(translator):
    source = """
    def calculate(x):
        factor = 2 + 3
        return factor * x
    """

    function = translator.translate(
        dedent(source),
        make_target(["x"])
    )

    x = function.parameters["x"]

    assert_equivalent(function.result, 5 * x)


@pytest.mark.parametrize(
    "expression",
    [
        "x / y",
        "x // y",
        "x % y",
        "x ** 2",
        "round(x)",
        "unknown + x",
        "[x, y]",
        "x.value",
        "x + True",
        "1.5",
        "x << 2",
        "True"
    ]
)
def test_unsupported_expressions(
    translator,
    expression
):
    source = (
        f"def calculate(x, y):\n"
        f"    return {expression}\n"
    )

    with pytest.raises(SymbolicTranslationError):
        translator.translate(
            source,
            make_target()
        )


@pytest.mark.parametrize(
    "source",
    [
        """
        def calculate(x):
            for i in range(x):
                pass
            return x
        """,
        """
        def calculate(x):
            while x > 0:
                x = x - 1
            return x
        """,
        """
        def calculate(x):
            x += 1
            return x
        """,
        """
        def calculate(x):
            assert x >= 0
            return x
        """,
        """
        def calculate(x):
            return
        """
    ]
)
def test_unsupported_statements(
    translator,
    source
):
    with pytest.raises(SymbolicTranslationError):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_missing_return_path(translator):
    source = """
    def calculate(x):
        if x > 0:
            return x
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="no explicit return"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_uninitialized_branch_variable(translator):
    source = """
    def calculate(x):
        if x > 0:
            value = x

        return value
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Undefined symbolic variable"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_signature_mismatch(translator):
    source = """
    def calculate(y, x):
        return x + y
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="signature mismatch"
    ):
        translator.translate(
            dedent(source),
            make_target()
        )


def test_missing_function(translator):
    source = """
    def other(x):
        return x
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Function not found"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_duplicate_function(translator):
    source = """
    def calculate(x):
        return x

    def calculate(x):
        return x + 1
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Duplicate function definition"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


@pytest.mark.parametrize(
    "signature",
    [
        "x=10",
        "*args",
        "**kwargs",
        "x, *, y",
        "x: float"
    ]
)
def test_unsupported_signatures(
    translator,
    signature
):
    source = (
        f"def calculate({signature}):\n"
        f"    return 10\n"
    )

    with pytest.raises(SymbolicTranslationError):
        translator.translate(
            source,
            make_target(["x"])
        )


def test_reject_decorated_function(translator):
    source = """
    @decorator
    def calculate(x):
        return x
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Decorated functions"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_reject_module_level_rebinding(translator):
    source = """
    def calculate(x):
        return x

    calculate = None
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Unsupported module-level statement"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_generated_source_is_not_executed(translator):
    source = """
    def calculate(x):
        return x

    raise RuntimeError("Source was executed")
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Unsupported module-level statement"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_invalid_syntax(translator):
    source = "def calculate(x) return x"

    with pytest.raises(
        SymbolicTranslationError,
        match="Invalid Python source"
    ):
        translator.translate(
            source,
            make_target(["x"])
        )


def test_ast_node_limit():
    translator = SymbolicTranslator(
        max_ast_nodes=5
    )

    source = "def calculate(x):\n    return x"

    with pytest.raises(
        SymbolicTranslationError,
        match="AST node limit exceeded"
    ):
        translator.translate(
            source,
            make_target(["x"])
        )


def test_symbolic_execution_limit():
    translator = SymbolicTranslator(
        max_steps=1
    )

    source = """
    def calculate(x):
        value = x + 1
        return value
    """

    with pytest.raises(
        SymbolicTranslationError,
        match="Symbolic execution limit exceeded"
    ):
        translator.translate(
            dedent(source),
            make_target(["x"])
        )


def test_target_isolation(translator):
    target = make_target(["x"])
    original = target.model_copy(deep=True)

    function = translator.translate(
        "def calculate(x):\n    return x",
        target
    )

    function.target.parameters.append("y")

    assert target == original
