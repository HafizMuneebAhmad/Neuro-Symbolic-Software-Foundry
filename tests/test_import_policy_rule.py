import ast
from uuid import uuid4

from foundry.agents.import_policy_rule import ImportPolicyRule
from foundry.agents.security_rule import SecurityRuleContext


def scan(source: str, file_path: str = "src/main.py"):
    context = SecurityRuleContext(
        artifact_id=uuid4(),
        file_path=file_path,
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


def test_allow_pytest_only_in_test_files():
    test_findings = scan(
        "import pytest",
        file_path="tests/test_core.py",
    )
    application_findings = scan(
        "import pytest",
        file_path="src/core.py",
    )

    assert test_findings == []
    assert len(application_findings) == 1
    assert application_findings[0].rule_id == "SEC004"