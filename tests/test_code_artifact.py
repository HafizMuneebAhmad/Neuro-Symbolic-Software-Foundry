from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeDraft,
    ModuleCodeArtifact
)


@pytest.fixture
def generated_file():
    return GeneratedFile(
        file_path="accounts.py",
        content="class AccountManager:\n    pass\n"
    )


def test_generated_file(generated_file):
    assert generated_file.file_path == "accounts.py"
    assert generated_file.content.endswith("\n")


def test_source_whitespace_preservation():
    source = "    return balance\n\n"

    file = GeneratedFile(
        file_path="accounts.py",
        content=source
    )

    assert file.content == source


def test_empty_package_file():
    file = GeneratedFile(
        file_path="__init__.py",
        content=""
    )

    assert file.content == ""


def test_empty_draft():
    with pytest.raises(ValidationError):
        ModuleCodeDraft(files=[])


def test_duplicate_file_paths(generated_file):
    with pytest.raises(
        ValidationError,
        match="Duplicate generated file paths"
    ):
        ModuleCodeDraft(
            files=[generated_file, generated_file]
        )


def test_module_artifact(generated_file):
    task_id = uuid4()

    artifact = ModuleCodeArtifact(
        task_id=task_id,
        module_name="accounts",
        files=[generated_file]
    )

    assert artifact.task_id == task_id
    assert artifact.module_name == "accounts"
    assert artifact.files == [generated_file]
    assert artifact.artifact_id is not None


def test_artifact_serialization(generated_file):
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="accounts",
        files=[generated_file]
    )

    restored = ModuleCodeArtifact.model_validate(
        artifact.model_dump(mode="json")
    )

    assert restored == artifact