import ast
from pathlib import PurePosixPath

from foundry.agents.code_file_validator import CodeFileValidator
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.code_artifact import ModuleCodeArtifact


class PythonASTValidator:

    DEFINITION_TYPES = (
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef
    )

    @staticmethod
    def parse_source(
        source: str,
        file_path: str
    ) -> ast.Module:

        try:
            tree = ast.parse(source, filename=file_path)

            compile(
                tree,
                file_path,
                "exec",
                dont_inherit=True
            )

            return tree

        except (SyntaxError, ValueError) as error:
            raise ValueError(
                f"Invalid Python syntax in {file_path}: {error}"
            ) from error

    @classmethod
    def extract_interfaces(
        cls,
        tree: ast.Module
    ) -> set[str]:

        interfaces: set[str] = set()

        for node in tree.body:

            if isinstance(node, cls.DEFINITION_TYPES):
                interfaces.add(node.name)

            if isinstance(node, ast.ClassDef):
                for member in node.body:

                    if isinstance(
                        member,
                        (ast.FunctionDef, ast.AsyncFunctionDef)
                    ):
                        interfaces.add(
                            f"{node.name}.{member.name}"
                        )

        return interfaces

    @staticmethod
    def parse_declared_signature(
        interface: str
    ) -> tuple[list[str], ast.FunctionDef | ast.AsyncFunctionDef] | None:

        opening_paren = interface.find("(")

        if opening_paren < 0:
            return None

        qualified_name = interface[:opening_paren].strip()
        name_parts = qualified_name.split(".")

        if (
            not qualified_name
            or not all(part.isidentifier() for part in name_parts)
        ):
            return None

        function_name = name_parts[-1]

        try:
            tree = ast.parse(
                f"def {function_name}{interface[opening_paren:]}:\n"
                "    pass"
            )
        except SyntaxError:
            return None

        if (
            len(tree.body) != 1
            or not isinstance(
                tree.body[0],
                (ast.FunctionDef, ast.AsyncFunctionDef)
            )
        ):
            return None

        return name_parts, tree.body[0]

    @classmethod
    def declared_interface_name(cls, interface: str) -> str:

        declared = cls.parse_declared_signature(interface)

        if declared is None:
            return interface

        return ".".join(declared[0])

    @staticmethod
    def signatures_match(
        expected: ast.FunctionDef | ast.AsyncFunctionDef,
        actual: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:

        return (
            ast.dump(actual.args) == ast.dump(expected.args)
            and (
                actual.returns is expected.returns
                or (
                    actual.returns is not None
                    and expected.returns is not None
                    and ast.dump(actual.returns) == ast.dump(expected.returns)
                )
            )
        )

    @classmethod
    def _matches_declared_signature(
        cls,
        interface: str,
        artifact: ModuleCodeArtifact
    ) -> bool:

        declared = cls.parse_declared_signature(interface)

        if declared is None:
            return False

        name_parts, expected = declared

        for file in artifact.files:
            path = CodeFileValidator.normalize_path(file.file_path)

            if PurePosixPath(path).suffix != ".py":
                continue

            tree = cls.parse_source(file.content, path)

            if len(name_parts) == 1:
                definitions = [
                    node for node in tree.body
                    if isinstance(
                        node,
                        (ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                    and node.name == name_parts[0]
                ]
            elif len(name_parts) == 2:
                definitions = [
                    member
                    for node in tree.body
                    if isinstance(node, ast.ClassDef)
                    and node.name == name_parts[0]
                    for member in node.body
                    if isinstance(
                        member,
                        (ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                    and member.name == name_parts[1]
                ]
            else:
                continue

            if any(
                cls.signatures_match(expected, definition)
                for definition in definitions
            ):
                return True

        return False

    @classmethod
    def analyze(
        cls,
        artifact: ModuleCodeArtifact
    ) -> dict[str, set[str]]:

        interfaces: dict[str, set[str]] = {}

        for file in artifact.files:

            path = CodeFileValidator.normalize_path(
                file.file_path
            )

            if PurePosixPath(path).suffix != ".py":
                continue

            tree = cls.parse_source(file.content, path)

            interfaces[path] = cls.extract_interfaces(tree)

        return interfaces

    @classmethod
    def validate(
        cls,
        module: ModuleSpec,
        artifact: ModuleCodeArtifact
    ) -> dict[str, list[str]]:

        if artifact.module_name != module.name:
            raise ValueError("Artifact module name mismatch")

        analysis = cls.analyze(artifact)

        if not analysis:
            raise ValueError("No Python source files found")

        available = set().union(*analysis.values())

        missing = set(module.public_interfaces) - available
        missing = {
            interface
            for interface in missing
            if not cls._matches_declared_signature(interface, artifact)
        }

        if missing:
            raise ValueError(
                f"Missing public interfaces: {sorted(missing)}"
            )

        # Static declaration validation only.
        # Generated code is not executed.

        return {
            path: sorted(interfaces)
            for path, interfaces in analysis.items()
        }
