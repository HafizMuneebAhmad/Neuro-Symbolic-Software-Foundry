from uuid import uuid4

import pytest

from foundry.agents.repaired_artifact_validator import RepairedArtifactValidator
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.artifact_revision import ArtifactRevision
from foundry.schemas.code_artifact import ModuleCodeArtifact


@pytest.fixture
def repair_case():
    module = ModuleSpec(
        name="balance",
        purpose="Calculate a non-negative balance.",
        files=["balance.py"],
        public_interfaces=["balance"],
    )
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name=module.name,
        files=[
            {
                "file_path": "balance.py",
                "content": "def balance(amount):\n    return max(0, amount)\n",
            }
        ],
    )
    revision = ArtifactRevision(
        module_name=module.name,
        attempt_number=1,
        parent_task_id=uuid4(),
        task_id=artifact.task_id,
        parent_artifact_id=uuid4(),
        artifact_id=artifact.artifact_id,
    )
    return revision, artifact, module


def test_returns_interfaces_from_repaired_source(repair_case):
    analysis = RepairedArtifactValidator.validate(*repair_case, target_language="python")

    assert analysis == {"balance.py": ["balance"]}


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("artifact_id", uuid4(), "Artifact ID"),
        ("task_id", uuid4(), "task ID"),
        ("module_name", "ledger", "declared module"),
    ],
)
def test_rejects_mismatched_revision(repair_case, field, value, message):
    revision, artifact, module = repair_case
    setattr(revision, field, value)

    with pytest.raises(ValueError, match=message):
        RepairedArtifactValidator.validate(revision, artifact, module, "python")


def test_rejects_repair_that_removes_required_interface(repair_case):
    revision, artifact, module = repair_case
    artifact.files[0].content = "def helper(amount):\n    return amount\n"

    with pytest.raises(ValueError):
        RepairedArtifactValidator.validate(revision, artifact, module, "python")