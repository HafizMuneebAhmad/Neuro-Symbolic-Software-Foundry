import ast
from uuid import uuid4

from foundry.agents.file_access_rule import FileAccessRule
from foundry.agents.security_rule import SecurityRuleContext
from foundry.schemas.security_finding import SecuritySeverity


def scan(source: str):
    context = SecurityRuleContext(
        artifact_id=uuid4(),
        file_path="src/main.py",
        source_code=source,
        tree=ast.parse(source),
    )

    return FileAccessRule().analyze(context)


def test_detect_directory_traversal():
    findings = scan(
        """
open("../config.json")
Path("../../data.txt").read_text()
"""
    )

    assert len(findings) == 2
    assert all(f.rule_id == "SEC003" for f in findings)
    assert all(f.severity == SecuritySeverity.HIGH for f in findings)


def test_detect_absolute_paths():
    findings = scan(
        r"""
open("/external/data.txt")
open(r"C:\\external\\data.txt")
"""
    )

    assert len(findings) == 2


def test_allow_relative_paths():
    findings = scan(
        """
open("data/input.csv")
Path("reports/output.txt").write_text("result")
"""
    )

    assert findings == []