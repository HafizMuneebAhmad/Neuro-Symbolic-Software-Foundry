import ast
import pytest

from uuid import uuid4

from foundry.agents.ast_code_analyzer import (
    ASTCodeAnalyzer,
    ASTAnalysisError,
)
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact,
)


def create_artifact(content, path="src/main.py"):
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="core",
        files=[
            GeneratedFile(
                file_path=path,
                content=content,
            )
        ],
    )


def test_valid_ast_analysis():
    artifact = create_artifact("def add(a, b):\n    return a + b")

    contexts = ASTCodeAnalyzer.analyze_all([artifact])

    assert len(contexts) == 1
    assert contexts[0].artifact_id == artifact.artifact_id
    assert isinstance(contexts[0].tree, ast.Module)
    assert isinstance(contexts[0].tree.body[0], ast.FunctionDef)


def test_reject_invalid_python():
    artifact = create_artifact("def broken(:")

    with pytest.raises(ASTAnalysisError):
        ASTCodeAnalyzer.analyze_all([artifact])


def test_reject_missing_python_files():
    artifact = create_artifact("Documentation", "README.md")

    with pytest.raises(ASTAnalysisError, match="No Python"):
        ASTCodeAnalyzer.analyze_all([artifact])