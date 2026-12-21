import ast

from pathlib import PurePosixPath

from foundry.agents.security_rule import SecurityRuleContext
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact,
)


class ASTAnalysisError(ValueError):
    pass


class ASTCodeAnalyzer:

    @staticmethod
    def parse(
        file: GeneratedFile,
    ) -> ast.Module:

        try:
            return ast.parse(
                source=file.content,
                filename=file.file_path,
                mode="exec",
            )

        except (SyntaxError, ValueError, RecursionError) as exc:
            raise ASTAnalysisError(
                f"Failed to parse {file.file_path}"
            ) from exc

    @classmethod
    def analyze(
        cls,
        artifact: ModuleCodeArtifact,
    ) -> list[SecurityRuleContext]:

        contexts = []

        for file in artifact.files:
            suffix = PurePosixPath(file.file_path).suffix.lower()

            if suffix not in {".py", ".pyw"}:
                continue

            tree = cls.parse(file)

            contexts.append(
                SecurityRuleContext(
                    artifact_id=artifact.artifact_id,
                    file_path=file.file_path,
                    source_code=file.content,
                    tree=tree,
                )
            )

        return contexts

    @classmethod
    def analyze_all(
        cls,
        artifacts: list[ModuleCodeArtifact],
    ) -> list[SecurityRuleContext]:

        contexts = []

        for artifact in artifacts:
            contexts.extend(cls.analyze(artifact))

        if not contexts:
            raise ASTAnalysisError(
                "No Python source files available for analysis."
            )

        return contexts