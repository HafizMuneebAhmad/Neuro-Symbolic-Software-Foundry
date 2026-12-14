from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.python_ast_validator import PythonASTValidator
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.code_artifact import ModuleCodeArtifact


class CoderOutputValidator:

    @classmethod
    def validate(
        cls,
        module: ModuleSpec,
        artifact: ModuleCodeArtifact,
        target_language: str
    ) -> dict[str, list[str]]:

        CodeFileValidator.validate(module, artifact)

        language = target_language.strip().lower()

        if language == "python":
            return PythonASTValidator.validate(
                module,
                artifact
            )

        raise ValueError(
            f"Unsupported validation language: {target_language}"
        )