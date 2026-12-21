from foundry.agents.security_rule import SecurityRule


class SecurityRuleRegistry:

    def __init__(self) -> None:
        self._rules: dict[str, SecurityRule] = {}

    def register(self, rule: SecurityRule) -> None:
        if not isinstance(rule, SecurityRule):
            raise TypeError("Invalid security rule.")

        rule_id = rule.rule_id

        if not rule_id or rule_id != rule_id.strip():
            raise ValueError("Invalid rule ID.")

        if rule_id in self._rules:
            raise ValueError(f"Duplicate rule ID: {rule_id}")

        self._rules[rule_id] = rule

    def get(self, rule_id: str) -> SecurityRule:
        if rule_id not in self._rules:
            raise KeyError(f"Unknown security rule: {rule_id}")

        return self._rules[rule_id]

    def get_all(self) -> tuple[SecurityRule, ...]:
        if not self._rules:
            raise ValueError("No security rules registered.")

        return tuple(
            self._rules[rule_id]
            for rule_id in sorted(self._rules)
        )

    def __len__(self) -> int:
        return len(self._rules)