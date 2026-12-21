import ast
import re

from foundry.agents.security_rule import (
    SecurityRule,
    SecurityRuleContext,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


class HardcodedSecretRule(SecurityRule):
    rule_id = "SEC001"
    severity = SecuritySeverity.HIGH

    SECRET_PATTERN = re.compile(
        r"(?:^|_)(?:"
        r"password|passwd|pwd|secret|token|"
        r"api_?key|private_?key|access_?key|"
        r"client_?secret|auth_?token"
        r")$",
        re.IGNORECASE,
    )

    @classmethod
    def is_sensitive_name(cls, name: str) -> bool:
        normalized = re.sub(
            r"([a-z0-9])([A-Z])",
            r"\1_\2",
            name,
        )

        return bool(cls.SECRET_PATTERN.search(normalized))

    @staticmethod
    def is_literal_secret(node: ast.AST | None) -> bool:
        return (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (str, bytes))
            and bool(node.value.strip())
        )

    @staticmethod
    def resolve_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id

        if isinstance(node, ast.Attribute):
            return node.attr

        if isinstance(node, ast.Subscript):
            key = node.slice

            if isinstance(key, ast.Constant):
                if isinstance(key.value, str):
                    return key.value

        return None

    def analyze(
        self,
        context: SecurityRuleContext,
    ) -> list[SecurityFinding]:

        findings = []

        for node in ast.walk(context.tree):

            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self._check(
                        context,
                        self.resolve_name(target),
                        node.value,
                        findings,
                    )

            elif isinstance(node, ast.AnnAssign):
                self._check(
                    context,
                    self.resolve_name(node.target),
                    node.value,
                    findings,
                )

            elif isinstance(node, ast.keyword):
                self._check(
                    context,
                    node.arg,
                    node.value,
                    findings,
                )

            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if (
                        isinstance(key, ast.Constant)
                        and isinstance(key.value, str)
                    ):
                        self._check(
                            context,
                            key.value,
                            value,
                            findings,
                        )

        return findings

    def _check(
        self,
        context: SecurityRuleContext,
        name: str | None,
        value: ast.AST | None,
        findings: list[SecurityFinding],
    ) -> None:

        if not name or not self.is_sensitive_name(name):
            return

        if not self.is_literal_secret(value):
            return

        assert isinstance(value, ast.Constant)

        findings.append(
            self.create_finding(
                context=context,
                line_number=value.lineno,
                message="Potential hardcoded secret detected.",
            )
        )