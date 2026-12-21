import pytest

from foundry.agents.security_rule import SecurityRule
from foundry.agents.security_rule_registry import SecurityRuleRegistry
from foundry.schemas.security_finding import SecuritySeverity


class DummyRule(SecurityRule):
    rule_id = "SEC001"
    severity = SecuritySeverity.HIGH

    def analyze(self, context):
        return []


def test_register_and_retrieve_rule():
    registry = SecurityRuleRegistry()
    rule = DummyRule()

    registry.register(rule)

    assert registry.get("SEC001") is rule
    assert registry.get_all() == (rule,)


def test_reject_duplicate_rule():
    registry = SecurityRuleRegistry()
    registry.register(DummyRule())

    with pytest.raises(ValueError, match="Duplicate rule ID"):
        registry.register(DummyRule())


def test_reject_empty_registry():
    registry = SecurityRuleRegistry()

    with pytest.raises(ValueError, match="No security rules"):
        registry.get_all()