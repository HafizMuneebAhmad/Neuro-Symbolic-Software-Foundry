import ast
from uuid import uuid4

from foundry.agents.import_policy_rule import ImportPolicyRule
from foundry.agents.security_rule import SecurityRuleContext


def scan(source: str):
    context = SecurityRuleContext(
        artifact_id=uuid4(),
        file_path="src/main.py",
        source_code=source,
        tree=ast.parse(source),
    )

    rule = ImportPolicyRule(project_modules={"core"})

    return rule.analyze(context)


def test_reject_unauthorized_imports():
    findings = scan(
        """
import subprocess as sp
from socket import socket
import ctypes
"""
    )

    assert len(findings) == 3
    assert all(f.rule_id == "SEC004" for f in findings)


def test_reject_dynamic_and_wildcard_imports():
    findings = scan(
        """
__import__(module_name)
from math import *
"""
    )

    assert len(findings) == 2


def test_allow_approved_dependencies():
    findings = scan(
        """
import math
from typing import Optional
from core.utils import calculate
"""
    )

    assert findings == []