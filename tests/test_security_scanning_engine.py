from uuid import uuid4
from unittest.mock import patch

import pytest

from foundry.agents.security_scanning_engine import (
    SecurityScanningEngine,
    SecurityScanError,
)
from foundry.agents.hardcoded_secret_rule import HardcodedSecretRule
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact,
)


def create_artifact(source: str):
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="core",
        files=[
            GeneratedFile(
                file_path="src/main.py",
                content=source,
            )
        ],
    )


def test_detect_multiple_security_violations():
    artifact = create_artifact(
        """
import subprocess
API_KEY = "dummy-secret"
eval(expression)
open("../config.json")
"""
    )

    engine = SecurityScanningEngine()
    files_scanned, findings = engine.scan([artifact])

    assert files_scanned == 1
    assert {f.rule_id for f in findings} == {
        "SEC001",
        "SEC002",
        "SEC003",
        "SEC004",
    }


def test_clean_code_scan():
    artifact = create_artifact(
        """
import math

def calculate(value):
    return math.sqrt(value)
"""
    )

    engine = SecurityScanningEngine()
    files_scanned, findings = engine.scan([artifact])

    assert files_scanned == 1
    assert findings == []


def test_allow_project_imports_and_pytest_in_generated_tests():
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="core",
        files=[
            GeneratedFile(
                file_path="core.py",
                content="def calculate(value: int) -> int:\n    return value\n",
            ),
            GeneratedFile(
                file_path="tests/test_core.py",
                content=(
                    "import pytest\n"
                    "from core import calculate\n"
                ),
            ),
        ],
    )

    _, findings = SecurityScanningEngine().scan([artifact])

    assert findings == []


def test_rule_failure_stops_scan():
    artifact = create_artifact("value = 10")
    engine = SecurityScanningEngine()

    with patch.object(
        HardcodedSecretRule,
        "analyze",
        side_effect=RuntimeError("Rule failure"),
    ):
        with pytest.raises(SecurityScanError, match="SEC001"):
            engine.scan([artifact])