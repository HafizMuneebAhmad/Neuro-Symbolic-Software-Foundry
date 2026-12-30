import ast

import pytest
import z3

from foundry.agents.symbolic_translator import SymbolicTranslator, SymbolicTranslationError
from foundry.agents.concrete_evaluator import ConcreteEvaluator, ConcreteEvaluationError
from foundry.schemas.verification_property import VerificationTarget


SOURCE = '''def add_positive_integers(a: int, b: int) -> int:
    result = a + b
    if result <= 0:
        return abs(result) if result != 0 else 1
    return result
'''
TARGET = VerificationTarget(module_name='adder', file_path='adder.py', function_name='add_positive_integers', parameters=['a', 'b'])


def test_positive_adder_symbolic_and_concrete():
    translated = SymbolicTranslator().translate(SOURCE, TARGET)
    solver = z3.SolverFor('QF_LIA')
    solver.add(translated.result <= 0)
    assert solver.check() == z3.unsat
    evaluator = ConcreteEvaluator()
    function = evaluator.prepare(SOURCE, TARGET)
    for a, b in [(0, 0), (-3, 1), (1, 3), (-8, -7), (10**50, -10**50)]:
        expected = abs(a + b) if a + b else 1
        assert evaluator.evaluate(function, {'a': a, 'b': b}) == expected
        assert z3.simplify(z3.substitute(translated.result, (translated.parameters['a'], z3.IntVal(a)), (translated.parameters['b'], z3.IntVal(b)))).as_long() == expected


@pytest.mark.parametrize('source', ['abs(True)', 'abs(1, 2)', 'abs(x=1)', 'other(1)', 'object.abs(1)'])
def test_reject_other_calls(source):
    expression = ast.parse(source, mode='eval').body
    with pytest.raises(SymbolicTranslationError):
        SymbolicTranslator().translate_expression(expression, {})
    with pytest.raises(ConcreteEvaluationError):
        ConcreteEvaluator().evaluate_expression(expression, {})


def test_reject_shadowed_abs():
    expression = ast.parse('abs(1)', mode='eval').body
    with pytest.raises(SymbolicTranslationError):
        SymbolicTranslator().translate_expression(expression, {'abs': z3.Int('abs')})
    with pytest.raises(ConcreteEvaluationError):
        ConcreteEvaluator().evaluate_expression(expression, {'abs': 1})
    with pytest.raises(SymbolicTranslationError, match='Shadowed'):
        SymbolicTranslator().resolve_function(ast.parse('def abs(x): return 0\ndef f(x): return abs(x)'), 'f')
