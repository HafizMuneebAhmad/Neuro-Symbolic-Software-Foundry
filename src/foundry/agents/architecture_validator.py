from pathlib import PurePosixPath, PureWindowsPath

from foundry.schemas.architecture import ArchitectureSchema


class ArchitectureSemanticValidator:

    @classmethod
    def validate(cls, architecture: ArchitectureSchema) -> None:
        cls.validate_file_ownership(architecture)
        cls.validate_public_interfaces(architecture)
        cls.validate_entrypoints(architecture)

    @staticmethod
    def normalize_path(file_path: str) -> str:
        normalized = file_path.strip().replace("\\", "/")
        path = PurePosixPath(normalized)

        if (
            not path.parts
            or path.is_absolute()
            or PureWindowsPath(normalized).drive
            or ".." in path.parts
            or normalized.endswith("/")
        ):
            raise ValueError(f"Invalid file path: {file_path}")

        return path.as_posix()

    @classmethod
    def validate_file_ownership(
        cls,
        architecture: ArchitectureSchema
    ) -> None:
        ownership: dict[str, str] = {}

        for module in architecture.modules:
            for file_path in module.files:
                normalized = cls.normalize_path(file_path)

                if normalized in ownership:
                    raise ValueError(
                        f"Duplicate file ownership: {normalized}"
                    )

                ownership[normalized] = module.name

    @staticmethod
    def validate_public_interfaces(
        architecture: ArchitectureSchema
    ) -> None:
        for module in architecture.modules:
            interfaces = [
                interface.strip()
                for interface in module.public_interfaces
            ]

            if any(not interface for interface in interfaces):
                raise ValueError(
                    f"Empty public interface in module: {module.name}"
                )

            if len(interfaces) != len(set(interfaces)):
                raise ValueError(
                    f"Duplicate public interfaces in module: {module.name}"
                )

    @staticmethod
    def validate_entrypoints(
        architecture: ArchitectureSchema
    ) -> None:
        if len(architecture.entrypoints) != len(
            set(architecture.entrypoints)
        ):
            raise ValueError("Duplicate entrypoints")