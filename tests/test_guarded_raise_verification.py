import pytest
import z3

from foundry.agents.symbolic_translator import SymbolicTranslator, SymbolicTranslationError
from foundry.agents.concrete_evaluator import ConcreteEvaluator
from foundry.schemas.verification_property import VerificationTarget


SOURCE = '''def add_numbers(x: int, y: int) -> int:
    if not (0 < x <= 1000):
        raise ValueError("Input x outside range")
    if not (0 < y <= 1000):
        raise ValueError("Input y outside range")
    result = x + y
    if result <= 0:
        raise ValueError("Result must be positive")
    return result
'''
TARGET = VerificationTarget(module_name='adder', file_path='adder.py', function_name='add_numbers', parameters=['x','y'])


def domain():
    x, y = z3.Ints('x y')
    return z3.And(x > 0, x <= 1000, y > 0, y <= 1000)


def test_guards_proven_unreachable_under_preconditions():
    symbolic = SymbolicTranslator().translate(SOURCE, TARGET, assumptions=domain())
    solver = z3.SolverFor('QF_LIA')
    x, y = z3.Ints('x y')
    solver.add(domain(), z3.Or(symbolic.result != x+y, symbolic.result <= 0))
    assert solver.check() == z3.unsat
    concrete = ConcreteEvaluator()
    function = concrete.prepare(SOURCE, TARGET)
    for values in [(1,1), (1000,1000), (1,1000), (250,750)]:
        assert concrete.evaluate(function, dict(zip(['x','y'],values))) == sum(values)


@pytest.mark.parametrize('assumptions', [None, z3.BoolVal(True), z3.And(z3.Int('x') >= 0, z3.Int('y') >= 0)])
def test_reachable_raise_never_proves_success(assumptions):
    with pytest.raises(SymbolicTranslationError, match='reachable exception'):
        SymbolicTranslator().translate(SOURCE, TARGET, assumptions=assumptions)


def test_bad_guard_rejects_valid_input():
    with pytest.raises(SymbolicTranslationError, match='reachable exception'):
        SymbolicTranslator().translate(SOURCE.replace('0 < x <= 1000','0 < x < 1000'), TARGET, assumptions=domain())


def test_no_result_can_be_proved_for_unconditional_raise():
    with pytest.raises(SymbolicTranslationError):
        SymbolicTranslator().translate('def add_numbers(x, y):\n    raise ValueError("failure")', TARGET, assumptions=domain())


def test_exception_constructor_is_never_executed_or_ignored():
    with pytest.raises(SymbolicTranslationError):
        SymbolicTranslator().translate(SOURCE.replace('ValueError("Input x outside range")','ValueError(other())'), TARGET, assumptions=domain())
