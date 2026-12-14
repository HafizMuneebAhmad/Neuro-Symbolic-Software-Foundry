from uuid import uuid4

import pytest

from foundry.agents.code_file_validator import CodeFileValidator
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
        files=[
            "accounts/__init__.py",
            "accounts/manager.py"
        ],
        public_interfaces=["AccountManager"]
    )


@pytest.fixture
def artifact():
    return ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="accounts",
        files=[
            GeneratedFile(
                file_path="accounts/__init__.py",
                content=""
            ),
            GeneratedFile(
                file_path="accounts/manager.py",
                content="class AccountManager:\n    pass\n"
            )
        ]
    )


def test_valid_file_ownership(module, artifact):
    CodeFileValidator.validate(module, artifact)


def test_module_name_mismatch(module, artifact):
    artifact.module_name = "transactions"

    with pytest.raises(ValueError, match="module name mismatch"):
        CodeFileValidator.validate(module, artifact)


def test_missing_file(module, artifact):
    artifact.files.pop()

    with pytest.raises(ValueError, match="Missing generated files"):
        CodeFileValidator.validate(module, artifact)


def test_unexpected_file(module, artifact):
    artifact.files.append(
        GeneratedFile(
            file_path="transactions/service.py",
            content="pass"
        )
    )

    with pytest.raises(ValueError, match="Unexpected generated files"):
        CodeFileValidator.validate(module, artifact)


def test_normalized_paths(module, artifact):
    artifact.files[0].file_path = "accounts\\__init__.py"

    CodeFileValidator.validate(module, artifact)


def test_duplicate_normalized_paths(module, artifact):
    artifact.files.append(
        GeneratedFile(
            file_path="accounts\\manager.py",
            content="pass"
        )
    )

    with pytest.raises(
        ValueError,
        match="Duplicate normalized file path"
    ):
        CodeFileValidator.validate(module, artifact)


def test_case_insensitive_collision(module, artifact):
    artifact.files.append(
        GeneratedFile(
            file_path="accounts/MANAGER.py",
            content="pass"
        )
    )

    with pytest.raises(
        ValueError,
        match="Duplicate normalized file path"
    ):
        CodeFileValidator.validate(module, artifact)


@pytest.mark.parametrize(
    "file_path",
    [
        "../outside.py",
        "/absolute/file.py",
        "C:\\outside.py",
        "accounts/../../outside.py",
        "accounts/file.py:stream",
        "accounts/file?.py",
        "accounts/file.py.",
        "accounts/folder /file.py",
        "accounts/file\x00.py"
    ]
)
def test_invalid_file_paths(file_path):
    with pytest.raises(ValueError, match="Invalid file path"):
        CodeFileValidator.normalize_path(file_path)


@pytest.mark.parametrize(
    "file_path",
    [
        "CON.py",
        "accounts/NUL.py",
        "accounts/AUX",
        "accounts/COM1.py",
        "accounts/LPT1.py"
    ]
)
def test_reserved_file_names(file_path):
    with pytest.raises(ValueError, match="Reserved file name"):
        CodeFileValidator.normalize_path(file_path)


def test_artifact_immutability(module, artifact):
    original_module = module.model_copy(deep=True)
    original_artifact = artifact.model_copy(deep=True)

    CodeFileValidator.validate(module, artifact)

    assert module == original_module
    assert artifact == original_artifact