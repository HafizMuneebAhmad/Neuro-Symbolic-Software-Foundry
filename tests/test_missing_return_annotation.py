import ast
from types import SimpleNamespace

import pytest

from foundry.agents.python_ast_validator import PythonASTValidator
from foundry_web import failure_diagnostics


@pytest.mark.parametrize(('expected', 'actual', 'matches'), [
    ('def f(x): pass', 'def f(x): pass', True),
    ('def f(x): pass', 'def f(x) -> int: pass', False),
    ('def f(x) -> int: pass', 'def f(x): pass', False),
    ('def f(x) -> int: pass', 'def f(x) -> int: pass', True),
    ('def f(x) -> str: pass', 'def f(x) -> int: pass', False),
])
def test_optional_return_annotations(expected, actual, matches):
    assert PythonASTValidator.signatures_match(ast.parse(expected).body[0], ast.parse(actual).body[0]) is matches


def test_safe_failure_diagnostics():
    state = {'errors': ['Task execution failed'], 'agent_results': {
        'provider': SimpleNamespace(error_message='503 UNAVAILABLE api_key=private-value'),
        'validator': SimpleNamespace(error_message="expected AST, got 'NoneType'"),
    }}
    diagnostics = failure_diagnostics(state)
    assert len(diagnostics) == 2
    assert 'private-value' not in str(diagnostics)
    assert '503' in diagnostics[0]
    assert 'return annotation' in diagnostics[1]
