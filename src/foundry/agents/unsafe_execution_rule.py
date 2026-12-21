import ast

from foundry.agents.security_rule import (
    SecurityRule,
    SecurityRuleContext,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


class UnsafeExecutionRule(SecurityRule):
    rule_id = "SEC002"
    severity = SecuritySeverity.CRITICAL

    BLOCKED_CALLS = frozenset({
        "eval",
        "exec",
        "builtins.eval",
        "builtins.exec",
        "os.system",
        "os.popen",
        "subprocess.getoutput",
        "subprocess.getstatusoutput",
    })

    SUBPROCESS_CALLS = frozenset({
        "subprocess.run",
        "subprocess.call",
        "subprocess.Popen",
        "subprocess.check_call",
        "subprocess.check_output",
    })

    @staticmethod
    def collect_imports(tree: ast.Module) -> dict[str, str]:
        imports = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports[alias.asname or alias.name] = alias.name

            elif isinstance(node, ast.ImportFrom):
                if not node.module or node.level:
                    continue

                for alias in node.names:
                    imports[alias.asname or alias.name] = (
                        f"{node.module}.{alias.name}"
                    )

        return imports

    @classmethod
    def resolve_call(
        cls,
        node: ast.AST,
        imports: dict[str, str],
    ) -> str | None:

        if isinstance(node, ast.Name):
            return imports.get(node.id, node.id)

        if isinstance(node, ast.Attribute):
            parent = cls.resolve_call(node.value, imports)

            if parent:
                return f"{parent}.{node.attr}"

        return None

    @staticmethod
    def has_unsafe_shell(node: ast.Call) -> bool:
        for keyword in node.keywords:
            if keyword.arg == "shell":
                return not (
                    isinstance(keyword.value, ast.Constant)
                    and keyword.value.value is False
                )

            if keyword.arg is None:
                return True

        return False

    def analyze(
        self,
        context: SecurityRuleContext,
    ) -> list[SecurityFinding]:

        findings = []
        imports = self.collect_imports(context.tree)

        for node in ast.walk(context.tree):
            if not isinstance(node, ast.Call):
                continue

            call_name = self.resolve_call(node.func, imports)

            if call_name in self.BLOCKED_CALLS:
                message = (
                    f"Restricted execution call detected: {call_name}"
                )

            elif (
                call_name in self.SUBPROCESS_CALLS
                and self.has_unsafe_shell(node)
            ):
                message = (
                    "Subprocess shell execution is enabled "
                    "or cannot be statically verified."
                )

            else:
                continue

            findings.append(
                self.create_finding(
                    context=context,
                    line_number=node.lineno,
                    message=message,
                )
            )

        return findings