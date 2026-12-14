from pathlib import PurePosixPath

from foundry.graph.state import FoundryState
from foundry.agents.dependency_context_resolver import (
    DependencyContextResolver
)
from foundry.agents.architecture_dependency import (
    ArchitectureDependencyAnalyzer
)
from foundry.agents.coder_output_validator import CoderOutputValidator
from foundry.agents.code_file_validator import CodeFileValidator
from foundry.schemas.code_artifact import ModuleCodeArtifact


class CodeArtifactCollector:

    @classmethod
    def collect(
        cls,
        state: FoundryState
    ) -> list[ModuleCodeArtifact]:

        architecture = state["architecture"]

        if architecture is None:
            raise ValueError("Architecture is missing")

        modules = {
            module.name: module
            for module in architecture.modules
        }

        execution_order = (
            ArchitectureDependencyAnalyzer.get_execution_order(
                architecture
            )
        )

        artifacts: list[ModuleCodeArtifact] = []

        for module_name in execution_order:

            artifact = DependencyContextResolver.resolve_artifact(
                state,
                module_name
            )

            CoderOutputValidator.validate(
                module=modules[module_name],
                artifact=artifact,
                target_language=state["requirement"].target_language
            )

            artifacts.append(artifact)

        return artifacts

    @classmethod
    def assemble(
        cls,
        artifacts: list[ModuleCodeArtifact]
    ) -> dict[str, str]:

        if not artifacts:
            raise ValueError("No code artifacts available")

        files: dict[str, str] = {}
        registered_paths: set[str] = set()
        registered_modules: set[str] = set()

        for artifact in artifacts:

            if artifact.module_name in registered_modules:
                raise ValueError(
                    f"Duplicate module artifact: {artifact.module_name}"
                )

            registered_modules.add(artifact.module_name)

            for file in artifact.files:

                path = CodeFileValidator.normalize_path(
                    file.file_path
                )

                canonical = path.casefold()

                if canonical in registered_paths:
                    raise ValueError(
                        f"Global file collision: {path}"
                    )

                registered_paths.add(canonical)
                files[path] = file.content

        for path in registered_paths:

            parents = PurePosixPath(path).parents

            for parent in parents:
                if parent.as_posix() in registered_paths:
                    raise ValueError(
                        f"File-directory collision: {path}"
                    )

        return dict(sorted(files.items()))

    @classmethod
    def build(
        cls,
        state: FoundryState
    ) -> dict[str, str]:

        artifacts = cls.collect(state)

        # In-memory assembly only; no filesystem writes.
        return cls.assemble(artifacts)