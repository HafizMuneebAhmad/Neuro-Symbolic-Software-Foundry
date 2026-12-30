import ast

from collections.abc import Iterable
from pathlib import PurePosixPath

from foundry.agents.security_rule import (
    SecurityRule,
    SecurityRuleContext,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


class ImportPolicyRule(SecurityRule):
    rule_id = "SEC004"
    severity = SecuritySeverity.HIGH

    DEFAULT_ALLOWED_MODULES = frozenset({
        "math",
        "statistics",
        "decimal",
        "fractions",
        "collections",
        "itertools",
        "functools",
        "operator",
        "dataclasses",
        "typing",
        "enum",
        "datetime",
        "json",
        "re",
        "string",
        "uuid",
        "pathlib",
        "pydantic",
        "__future__",
    })

    def __init__(
        self,
        allowed_modules: Iterable[str] | None = None,
        project_modules: Iterable[str] = (),
    ) -> None:

        self.allowed_modules = (
            self.DEFAULT_ALLOWED_MODULES
            if allowed_modules is None
            else frozenset(allowed_modules)
        )

        self.project_modules = frozenset(project_modules)

    def is_allowed(
        self,
        module: str,
        *,
        file_path: str | None = None
    ) -> bool:
        root = module.split(".", 1)[0]
        path = PurePosixPath(file_path) if file_path is not None else None
        is_test_file = (
            path is not None
            and path.suffix.lower() == ".py"
            and (
                "tests" in path.parts
                or path.name.startswith("test_")
            )
        )

        return (
            root in self.allowed_modules
            or root in self.project_modules
            or (root == "pytest" and is_test_file)
        )

    def analyze(
        self,
        context: SecurityRuleContext,
    ) -> list[SecurityFinding]:

        findings = []

        for node in ast.walk(context.tree):

            if isinstance(node, ast.Import):
                for alias in node.names:
                    if not self.is_allowed(
                        alias.name,
                        file_path=context.file_path
                    ):
                        findings.append(
                            self.create_finding(
                                context=context,
                                line_number=node.lineno,
                                message=(
                                    f"Unauthorized import: {alias.name}"
                                ),
                            )
                        )

            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    message = "Unresolved relative import."

                elif not node.module:
                    message = "Invalid import source."

                elif not self.is_allowed(
                    node.module,
                    file_path=context.file_path
                ):
                    message = f"Unauthorized import: {node.module}"

                elif any(alias.name == "*" for alias in node.names):
                    message = "Wildcard imports are prohibited."

                else:
                    continue

                findings.append(
                    self.create_finding(
                        context=context,
                        line_number=node.lineno,
                        message=message,
                    )
                )

            elif isinstance(node, ast.Call):
                if self.is_dynamic_import(node):
                    findings.append(
                        self.create_finding(
                            context=context,
                            line_number=node.lineno,
                            message="Dynamic import is prohibited.",
                        )
                    )

        return findings

    @staticmethod
    def is_dynamic_import(node: ast.Call) -> bool:
        func = node.func

        if isinstance(func, ast.Name):
            return func.id == "__import__"

        if isinstance(func, ast.Attribute):
            return (
                isinstance(func.value, ast.Name)
                and (
                    (func.value.id, func.attr)
                    in {
                        ("importlib", "import_module"),
                        ("builtins", "__import__"),
                    }
                )
            )

        return False