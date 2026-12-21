import ast
from uuid import uuid4

from foundry.agents.hardcoded_secret_rule import HardcodedSecretRule
from foundry.agents.security_rule import SecurityRuleContext
from foundry.schemas.security_finding import SecuritySeverity


def scan(source: str):
    context = SecurityRuleContext(
        artifact_id=uuid4(),
        file_path="src/config.py",
        source_code=source,
        tree=ast.parse(source),
    )

    return HardcodedSecretRule().analyze(context)


def test_detect_hardcoded_secrets():
    findings = scan(
        """
API_KEY = "dummy-value"
self.password = "dummy-password"
config = {"access_token": "dummy-token"}
connect(client_secret="dummy-secret")
"""
    )

    assert len(findings) == 4
    assert all(f.rule_id == "SEC001" for f in findings)
    assert all(f.severity == SecuritySeverity.HIGH for f in findings)


def test_ignore_dynamic_credentials():
    findings = scan(
        """
API_KEY = os.getenv("API_KEY")
password = get_password()
token = os.environ["TOKEN"]
username = "admin"
"""
    )

    assert findings == []


def test_secret_value_not_exposed():
    findings = scan('password = "dummy-sensitive-value"')

    assert len(findings) == 1
    assert "dummy-sensitive-value" not in findings[0].model_dump_json()