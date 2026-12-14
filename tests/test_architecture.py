
import pytest

from pydantic import ValidationError

from foundry.schemas.architecture import (
    ModuleSpec,
    ArchitectureSchema
)


def create_module(name, dependencies=None):

    return ModuleSpec(
        name=name,
        purpose=f"Handles {name} responsibilities",
        files=[f"{name}.py"],
        dependencies=dependencies or [],
        public_interfaces=["execute"]
    )


def test_valid_architecture():

    architecture = ArchitectureSchema(
        project_name="Authentication System",
        project_description="A modular authentication platform",
        modules=[
            create_module("database"),
            create_module("authentication", ["database"]),
            create_module("api", ["authentication"])
        ],
        entrypoints=["api"]
    )

    assert len(architecture.modules) == 3


def test_duplicate_module_names():

    with pytest.raises(ValidationError):

        ArchitectureSchema(
            project_name="Authentication System",
            project_description="A modular authentication platform",
            modules=[
                create_module("database"),
                create_module("database")
            ],
            entrypoints=["database"]
        )


def test_unknown_dependency():

    with pytest.raises(ValidationError):

        ArchitectureSchema(
            project_name="Authentication System",
            project_description="A modular authentication platform",
            modules=[
                create_module("api", ["missing_module"])
            ],
            entrypoints=["api"]
        )


def test_circular_dependencies():

    with pytest.raises(ValidationError):

        ArchitectureSchema(
            project_name="Authentication System",
            project_description="A modular authentication platform",
            modules=[
                create_module("database", ["api"]),
                create_module("api", ["database"])
            ],
            entrypoints=["api"]
        )


def test_unknown_entrypoint():

    with pytest.raises(ValidationError):

        ArchitectureSchema(
            project_name="Authentication System",
            project_description="A modular authentication platform",
            modules=[create_module("database")],
            entrypoints=["unknown"]
        )


def test_duplicate_module_dependencies():

    with pytest.raises(ValidationError):

        create_module(
            "api",
            ["database", "database"]
        )
