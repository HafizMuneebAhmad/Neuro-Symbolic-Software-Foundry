import pytest

from foundry.agents.architecture_dependency import (
    ArchitectureDependencyAnalyzer
)
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


@pytest.fixture
def architecture():
    modules = {
        "core": [],
        "storage": ["core"],
        "service": ["core", "storage"],
        "api": ["service"],
        "logging": []
    }

    return ArchitectureSchema(
        project_name="Dependency System",
        project_description="A modular dependency analysis system.",
        modules=[
            ModuleSpec(
                name=name,
                purpose=f"Handle {name} responsibilities.",
                files=[f"{name}.py"],
                dependencies=dependencies,
                public_interfaces=[f"{name.capitalize()}Manager"]
            )
            for name, dependencies in modules.items()
        ],
        entrypoints=["api"]
    )


def test_dependency_graph(architecture):
    graph = ArchitectureDependencyAnalyzer.build_dependency_graph(
        architecture
    )

    assert graph["core"] == set()
    assert graph["service"] == {"core", "storage"}
    assert graph["api"] == {"service"}


def test_execution_layers(architecture):
    layers = ArchitectureDependencyAnalyzer.get_execution_layers(
        architecture
    )

    assert layers == [
        ["core", "logging"],
        ["storage"],
        ["service"],
        ["api"]
    ]


def test_execution_order(architecture):
    order = ArchitectureDependencyAnalyzer.get_execution_order(
        architecture
    )

    assert order == [
        "core",
        "logging",
        "storage",
        "service",
        "api"
    ]


def test_transitive_dependencies(architecture):
    dependencies = (
        ArchitectureDependencyAnalyzer.get_transitive_dependencies(
            architecture,
            "api"
        )
    )

    assert dependencies == {"core", "storage", "service"}


def test_dependents(architecture):
    dependents = ArchitectureDependencyAnalyzer.get_dependents(
        architecture,
        "core"
    )

    assert dependents == {"storage", "service"}


def test_unknown_module(architecture):
    with pytest.raises(KeyError, match="Unknown module"):
        ArchitectureDependencyAnalyzer.get_transitive_dependencies(
            architecture,
            "unknown"
        )


def test_architecture_immutability(architecture):
    original = architecture.model_copy(deep=True)

    ArchitectureDependencyAnalyzer.get_execution_layers(
        architecture
    )

    ArchitectureDependencyAnalyzer.get_transitive_dependencies(
        architecture,
        "api"
    )

    assert architecture == original