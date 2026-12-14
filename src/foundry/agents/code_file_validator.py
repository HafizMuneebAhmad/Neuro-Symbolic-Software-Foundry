from pathlib import PurePosixPath

from foundry.agents.architecture_validator import (
    ArchitectureSemanticValidator
)
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.code_artifact import ModuleCodeArtifact


class CodeFileValidator:

    RESERVED_NAMES = frozenset({
        "CON", "PRN", "AUX", "NUL",
        *[f"COM{i}" for i in range(1, 10)],
        *[f"LPT{i}" for i in range(1, 10)]
    })

    @classmethod
    def normalize_path(cls, file_path: str) -> str:
        normalized = ArchitectureSemanticValidator.normalize_path(
            file_path
        )

        for part in PurePosixPath(normalized).parts:
            if (
                any(char in part for char in '<>:"|?*')
                or any(ord(char) < 32 for char in part)
                or part.endswith((".", " "))
            ):
                raise ValueError(f"Invalid file path: {file_path}")

            stem = part.split(".")[0].upper()

            if stem in cls.RESERVED_NAMES:
                raise ValueError(f"Reserved file name: {file_path}")

        return normalized

    @classmethod
    def validate_paths(cls, paths: list[str]) -> set[str]:
        normalized_paths: set[str] = set()
        casefolded_paths: set[str] = set()

        for path in paths:
            normalized = cls.normalize_path(path)
            casefolded = normalized.casefold()

            if casefolded in casefolded_paths:
                raise ValueError(
                    f"Duplicate normalized file path: {normalized}"
                )

            normalized_paths.add(normalized)
            casefolded_paths.add(casefolded)

        return normalized_paths

    @classmethod
    def validate(
        cls,
        module: ModuleSpec,
        artifact: ModuleCodeArtifact
    ) -> None:

        if artifact.module_name != module.name:
            raise ValueError("Artifact module name mismatch")

        expected = cls.validate_paths(module.files)

        generated = cls.validate_paths([
            file.file_path
            for file in artifact.files
        ])

        unexpected = generated - expected
        missing = expected - generated

        if unexpected:
            raise ValueError(
                f"Unexpected generated files: {sorted(unexpected)}"
            )

        if missing:
            raise ValueError(
                f"Missing generated files: {sorted(missing)}"
            )