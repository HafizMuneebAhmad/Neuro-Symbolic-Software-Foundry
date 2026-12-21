import ast
from uuid import uuid4

from foundry.agents.security_rule import SecurityRuleContext
from foundry.agents.unsafe_execution_rule import UnsafeExecutionRule
from foundry.schemas.security_finding import SecuritySeverity


def scan(source: str):
    context = SecurityRuleContext(
        artifact_id=uuid4(),
        file_path="src/main.py",
        source_code=source,
        tree=ast.parse(source),
    )

    return UnsafeExecutionRule().analyze(context)


def test_detect_restricted_execution():
    findings = scan(
        """
import os
eval(expression)
exec(source)
os.system(command)
"""
    )

    assert len(findings) == 3
    assert all(f.rule_id == "SEC002" for f in findings)
    assert all(
        f.severity == SecuritySeverity.CRITICAL
        for f in findings
    )


def test_detect_unsafe_subprocess():
    findings = scan(
        """
import subprocess as sp
sp.run(command, shell=True)
sp.Popen(command, shell=dynamic_value)
"""
    )

    assert len(findings) == 2


def test_allow_safe_operations():
    findings = scan(
        """
import subprocess
import ast

ast.literal_eval(value)
subprocess.run(["python", "--version"], shell=False)
print("Hello")
"""
    )

    assert findings == []