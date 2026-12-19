from dataclasses import replace
from textwrap import dedent
from uuid import uuid4

import pytest
import z3

from foundry.agents.concrete_evaluator import (
    ConcreteEvaluator,
    ConcreteEvaluationError
)

from foundry.agents.property_testing_engine import (
    PropertyTestingEngine,
    PropertyTestingStatus,
    PropertyTestingResult
)

from foundry.agents.symbolic_translator import SymbolicTranslator
from foundry.agents.proof_obligation_builder import ProofObligation

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty
)


VALID_SOURCE = (
    "def calculate(x):\n"
    "    return x + 1\n"
)


INVALID_SOURCE = (
    "def calculate(x):\n"
    "    return x - 1\n"
)


@pytest.fixture
def engine():
    return PropertyTestingEngine(
        max_examples=100,
        min_value=-100,
        max_value=100
    )


def make_obligation(source=VALID_SOURCE):

    target = VerificationTarget(
        module_name="calculator",
        file_path="calculator.py",
        function_name="calculate",
        parameters=["x"]
    )

    symbolic_function = SymbolicTranslator().translate(
        source,
        target
    )

    x = symbolic_function.parameters["x"]
    result = z3.Int("result")

    return ProofObligation(
        specification_id=uuid4(),
        plan_id=uuid4(),

        property=VerificationProperty(
            target=target,
            constraint_id="POST_001",
            precondition_ids=["PRE_001"]
        ),

        symbolic_function=symbolic_function,
        assumptions=x >= 0,
        implementation_relation=(
            result == symbolic_function.result
        ),
        postcondition=result >= 0,
        result_symbol=result
    )


def test_valid_property(engine):

    obligation = make_obligation()

    result = engine.check(
        obligation,
        VALID_SOURCE
    )

    assert isinstance(
        result,
        PropertyTestingResult
    )

    assert (
        result.status
        == PropertyTestingStatus.NO_COUNTEREXAMPLE
    )

    assert result.valid_examples > 0
    assert result.counterexample is None


def test_counterexample(engine):

    obligation = make_obligation(
        INVALID_SOURCE
    )

    result = engine.check(
        obligation,
        INVALID_SOURCE
    )

    assert (
        result.status
        == PropertyTestingStatus.COUNTEREXAMPLE
    )

    assert result.counterexample == {"x": 0}
    assert result.actual_result == -1
    assert result.symbolic_result == -1


def test_translation_mismatch(engine):

    obligation = make_obligation(
        VALID_SOURCE
    )

    result = engine.check(
        obligation,
        INVALID_SOURCE
    )

    assert (
        result.status
        == PropertyTestingStatus.TRANSLATION_MISMATCH
    )

    assert (
        result.actual_result
        != result.symbolic_result
    )


def test_no_valid_input(engine):

    obligation = make_obligation()

    x = obligation.symbolic_function.parameters["x"]

    obligation = replace(
        obligation,
        assumptions=x > 1000
    )

    result = engine.check(
        obligation,
        VALID_SOURCE
    )

    assert (
        result.status
        == PropertyTestingStatus.NO_VALID_INPUT
    )

    assert result.valid_examples == 0
    assert result.counterexample is None


def test_result_identity(engine):

    obligation = make_obligation()

    result = engine.check(
        obligation,
        VALID_SOURCE
    )

    assert result.specification_id == obligation.specification_id
    assert result.plan_id == obligation.plan_id
    assert result.property_id == obligation.property_id
    assert result.constraint_id == obligation.constraint_id


def test_example_counts(engine):

    result = engine.check(
        make_obligation(),
        VALID_SOURCE
    )

    assert (
        result.tested_examples
        >= result.valid_examples
        > 0
    )


def test_assumption_filter(engine):

    obligation = make_obligation()

    assert engine.satisfies_assumptions(
        obligation,
        {"x": 10}
    )

    assert not engine.satisfies_assumptions(
        obligation,
        {"x": -10}
    )


def test_postcondition_evaluation(engine):

    obligation = make_obligation()

    assert engine.satisfies_postcondition(
        obligation,
        {"x": 10},
        11
    )

    assert not engine.satisfies_postcondition(
        obligation,
        {"x": 10},
        -1
    )


def test_symbolic_result_evaluation(engine):

    obligation = make_obligation()

    assert engine.evaluate_symbolic_result(
        obligation,
        {"x": 10}
    ) == 11


def test_conditional_source(engine):

    source = dedent("""
        def calculate(x):
            if x < 0:
                return -x
            return x
    """)

    obligation = make_obligation(source)

    obligation = replace(
        obligation,
        assumptions=z3.BoolVal(True)
    )

    result = engine.check(
        obligation,
        source
    )

    assert (
        result.status
        == PropertyTestingStatus.NO_COUNTEREXAMPLE
    )


def test_concrete_branch_assignments():

    source = dedent("""
        def calculate(x):
            if x >= 0:
                value = x
            else:
                value = -x

            return value + 1
    """)

    obligation = make_obligation(source)

    evaluator = ConcreteEvaluator()

    function = evaluator.prepare(
        source,
        obligation.property.target
    )

    assert evaluator.evaluate(
        function,
        {"x": 5}
    ) == 6

    assert evaluator.evaluate(
        function,
        {"x": -5}
    ) == 6


def test_concrete_boolean_expression():

    source = dedent("""
        def calculate(x):
            valid = 0 <= x <= 100

            if valid and not (x == 5):
                return x

            return 0
    """)

    obligation = make_obligation(source)

    evaluator = ConcreteEvaluator()

    function = evaluator.prepare(
        source,
        obligation.property.target
    )

    assert evaluator.evaluate(
        function,
        {"x": 10}
    ) == 10

    assert evaluator.evaluate(
        function,
        {"x": 5}
    ) == 0

    assert evaluator.evaluate(
        function,
        {"x": 200}
    ) == 0


def test_conditional_expression():

    source = dedent("""
        def calculate(x):
            return x if x >= 0 else -x
    """)

    obligation = make_obligation(source)

    evaluator = ConcreteEvaluator()

    function = evaluator.prepare(
        source,
        obligation.property.target
    )

    assert evaluator.evaluate(
        function,
        {"x": -10}
    ) == 10


def test_reject_arbitrary_function_calls():

    evaluator = ConcreteEvaluator()

    obligation = make_obligation()

    source = (
        "def calculate(x):\n"
        "    return unknown_function(x)\n"
    )

    function = evaluator.prepare(
        source,
        obligation.property.target
    )

    with pytest.raises(
        ConcreteEvaluationError,
        match="Unsupported expression"
    ):
        evaluator.evaluate(
            function,
            {"x": 10}
        )


def test_missing_input():

    evaluator = ConcreteEvaluator()

    obligation = make_obligation()

    function = evaluator.prepare(
        VALID_SOURCE,
        obligation.property.target
    )

    with pytest.raises(
        ConcreteEvaluationError,
        match="Input parameter mismatch"
    ):
        evaluator.evaluate(
            function,
            {}
        )


def test_reject_boolean_input():

    evaluator = ConcreteEvaluator()

    obligation = make_obligation()

    function = evaluator.prepare(
        VALID_SOURCE,
        obligation.property.target
    )

    with pytest.raises(
        ConcreteEvaluationError,
        match="Only integer inputs"
    ):
        evaluator.evaluate(
            function,
            {"x": True}
        )


def test_deterministic_counterexample(engine):

    obligation = make_obligation(
        INVALID_SOURCE
    )

    first = engine.check(
        obligation,
        INVALID_SOURCE
    )

    second = engine.check(
        obligation,
        INVALID_SOURCE
    )

    assert first == second


@pytest.mark.parametrize(
    "max_examples",
    [0, -1, -10]
)
def test_invalid_max_examples(max_examples):

    with pytest.raises(
        ValueError,
        match="Maximum examples must be positive"
    ):
        PropertyTestingEngine(
            max_examples=max_examples
        )


def test_invalid_input_range():

    with pytest.raises(
        ValueError,
        match="Invalid integer input range"
    ):
        PropertyTestingEngine(
            min_value=100,
            max_value=-100
        )
