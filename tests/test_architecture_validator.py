import pytest

from foundry.agents.architecture_validator import (
    ArchitectureSemanticValidator
)
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


@pytest.fixture
def architecture():
    return ArchitectureSchema(
        project_name="Inventory System",
        project_description="A modular inventory management system.",
        modules=[
            ModuleSpec(
                name="inventory",
                purpose="Manage inventory stock quantities.",
                files=["src/inventory.py"],
                public_interfaces=["InventoryManager"]
            ),
            ModuleSpec(
                name="orders",
                purpose="Manage customer order processing.",
                files=["src/orders.py"],
                dependencies=["inventory"],
                public_interfaces=["OrderManager"]
            )
        ],
        entrypoints=["orders"]
    )


def test_valid_architecture(architecture):
    ArchitectureSemanticValidator.validate(architecture)


def test_duplicate_file_ownership(architecture):
    architecture.modules[1].files = ["src/inventory.py"]

    with pytest.raises(ValueError, match="Duplicate file ownership"):
        ArchitectureSemanticValidator.validate(architecture)


def test_normalized_duplicate_path(architecture):
    architecture.modules[1].files = ["src\\inventory.py"]

    with pytest.raises(ValueError, match="Duplicate file ownership"):
        ArchitectureSemanticValidator.validate(architecture)


@pytest.mark.parametrize(
    "file_path",
    [
        "",
        "../outside.py",
        "/etc/config.py",
        "C:\\system\\file.py",
        "src/../../outside.py",
        "src/"
    ]
)
def test_invalid_file_path(architecture, file_path):
    architecture.modules[0].files = [file_path]

    with pytest.raises(ValueError, match="Invalid file path"):
        ArchitectureSemanticValidator.validate(architecture)


def test_duplicate_public_interfaces(architecture):
    architecture.modules[0].public_interfaces = [
        "InventoryManager",
        "InventoryManager"
    ]

    with pytest.raises(ValueError, match="Duplicate public interfaces"):
        ArchitectureSemanticValidator.validate(architecture)


def test_empty_public_interface(architecture):
    architecture.modules[0].public_interfaces = [" "]

    with pytest.raises(ValueError, match="Empty public interface"):
        ArchitectureSemanticValidator.validate(architecture)


def test_duplicate_entrypoints(architecture):
    architecture.entrypoints = ["orders", "orders"]

    with pytest.raises(ValueError, match="Duplicate entrypoints"):
        ArchitectureSemanticValidator.validate(architecture)