import ast

from pathlib import PurePosixPath, PureWindowsPath

from foundry.agents.security_rule import (
    SecurityRule,
    SecurityRuleContext,
)
from foundry.schemas.security_finding import (
    SecurityFinding,
    SecuritySeverity,
)


class FileAccessRule(SecurityRule):
    rule_id = "SEC003"
    severity = SecuritySeverity.HIGH

    FILE_OPERATIONS = frozenset({
        "open",
        "builtins.open",
        "io.open",
        "os.open",
        "os.remove",
        "os.unlink",
        "os.rmdir",
        "shutil.rmtree",
    })

    PATH_METHODS = frozenset({
        "open",
        "read_text",
        "read_bytes",
        "write_text",
        "write_bytes",
        "unlink",
        "rmdir",
    })

    @staticmethod
    def is_unsafe_path(value: str) -> bool:
        posix_path = PurePosixPath(value)
        windows_path = PureWindowsPath(value)

        return (
            bool(posix_path.root)
            or bool(windows_path.anchor)
            or ".." in posix_path.parts
            or ".." in windows_path.parts
            or "\x00" in value
        )

    @staticmethod
    def resolve_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id

        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
        ):
            return f"{node.value.id}.{node.attr}"

        return None

    @classmethod
    def extract_paths(cls, node: ast.Call) -> list[ast.AST]:
        name = cls.resolve_name(node.func)

        if name in cls.FILE_OPERATIONS:
            if node.args:
                return [node.args[0]]

            return [
                keyword.value
                for keyword in node.keywords
                if keyword.arg in {"file", "path"}
            ]

        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in cls.PATH_METHODS
            and isinstance(node.func.value, ast.Call)
        ):
            constructor = node.func.value

            if cls.resolve_name(constructor.func) in {
                "Path",
                "pathlib.Path",
            }:
                return list(constructor.args)

        return []

    def analyze(
        self,
        context: SecurityRuleContext,
    ) -> list[SecurityFinding]:

        findings = []

        for node in ast.walk(context.tree):
            if not isinstance(node, ast.Call):
                continue

            for path in self.extract_paths(node):
                if not isinstance(path, ast.Constant):
                    continue

                if not isinstance(path.value, str):
                    continue

                if not self.is_unsafe_path(path.value):
                    continue

                findings.append(
                    self.create_finding(
                        context=context,
                        line_number=node.lineno,
                        message=(
                            "Absolute path or directory traversal "
                            "detected in file operation."
                        ),
                    )
                )

                break

        return findings