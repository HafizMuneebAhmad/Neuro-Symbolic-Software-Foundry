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