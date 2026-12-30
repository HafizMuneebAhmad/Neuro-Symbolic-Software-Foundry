from uuid import uuid4

import pytest

from foundry.agents.python_ast_validator import PythonASTValidator
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)


@pytest.fixture
def module():
    return ModuleSpec(
        name="accounts",
        purpose="Manage customer accounts and balances.",
        files=["accounts.py"],
        public_interfaces=[
            "AccountManager",
            "AccountManager.withdraw",
            "validate_balance"
        ]
    )


@pytest.fixture
def artifact():
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="accounts",
        files=[
            GeneratedFile(
                file_path="accounts.py",
                content=(
                    "class AccountManager:\n"
                    "    def withdraw(self, amount):\n"
                    "        return amount\n"
                    "\n"
                    "def validate_balance(balance):\n"
                    "    return balance >= 0\n"
                )
            )
        ]
    )


def test_valid_python_artifact(module, artifact):
    result = PythonASTValidator.validate(module, artifact)

    assert result == {
        "accounts.py": [
            "AccountManager",
            "AccountManager.withdraw",
            "validate_balance"
        ]
    }


def test_invalid_syntax(module, artifact):
    artifact.files[0].content = "def broken(:\n    pass"

    with pytest.raises(ValueError, match="Invalid Python syntax"):
        PythonASTValidator.validate(module, artifact)


def test_invalid_control_flow(module, artifact):
    artifact.files[0].content = "return 100"

    with pytest.raises(ValueError, match="Invalid Python syntax"):
        PythonASTValidator.validate(module, artifact)


def test_missing_public_interface(module, artifact):
    module.public_interfaces = ["UnknownManager"]

    with pytest.raises(ValueError, match="Missing public interfaces"):
        PythonASTValidator.validate(module, artifact)


def test_missing_class_method(module, artifact):
    module.public_interfaces = ["AccountManager.deposit"]

    with pytest.raises(ValueError, match="Missing public interfaces"):
        PythonASTValidator.validate(module, artifact)


def test_function_signature_contract(module, artifact):
    module.public_interfaces = ["double_number(value: int) -> int"]
    artifact.files[0].content = (
        "def double_number(value: int) -> int:\n"
        "    return value * 2\n"
    )

    assert PythonASTValidator.validate(module, artifact) == {
        "accounts.py": ["double_number"]
    }


def test_function_signature_must_match_annotations(module, artifact):
    module.public_interfaces = ["double_number(value: int) -> int"]
    artifact.files[0].content = (
        "def double_number(value):\n"
        "    return value * 2\n"
    )

    with pytest.raises(ValueError, match="Missing public interfaces"):
        PythonASTValidator.validate(module, artifact)


def test_async_interfaces():
    tree = PythonASTValidator.parse_source(
        "async def process():\n    pass\n"
        "\n"
        "class Service:\n"
        "    async def execute(self):\n"
        "        pass\n",
        "service.py"
    )

    assert PythonASTValidator.extract_interfaces(tree) == {
        "process",
        "Service",
        "Service.execute"
    }


def test_nested_function_exclusion():
    tree = PythonASTValidator.parse_source(
        "def outer():\n"
        "    def inner():\n"
        "        pass\n",
        "nested.py"
    )

    assert PythonASTValidator.extract_interfaces(tree) == {
        "outer"
    }


def test_multiple_source_files(module, artifact):
    module.files.append("utils.py")
    module.public_interfaces.append("calculate_fee")

    artifact.files.append(
        GeneratedFile(
            file_path="utils.py",
            content="def calculate_fee(amount):\n    return amount"
        )
    )

    result = PythonASTValidator.validate(module, artifact)

    assert result["utils.py"] == ["calculate_fee"]


def test_non_python_files_ignored(module, artifact):
    artifact.files.append(
        GeneratedFile(
            file_path="config.json",
            content='{"enabled": true}'
        )
    )

    result = PythonASTValidator.validate(module, artifact)

    assert "config.json" not in result


def test_no_python_files(module, artifact):
    artifact.files = [
        GeneratedFile(
            file_path="config.json",
            content="{}"
        )
    ]

    with pytest.raises(ValueError, match="No Python source files"):
        PythonASTValidator.validate(module, artifact)


def test_module_name_mismatch(module, artifact):
    artifact.module_name = "transactions"

    with pytest.raises(ValueError, match="module name mismatch"):
        PythonASTValidator.validate(module, artifact)


def test_source_is_not_executed():
    tree = PythonASTValidator.parse_source(
        "raise RuntimeError('Must not execute')\n"
        "def process():\n    pass\n",
        "service.py"
    )

    assert PythonASTValidator.extract_interfaces(tree) == {
        "process"
    }


def test_artifact_immutability(module, artifact):
    original_module = module.model_copy(deep=True)
    original_artifact = artifact.model_copy(deep=True)

    PythonASTValidator.validate(module, artifact)

    assert module == original_module
    assert artifact == original_artifact