import json
from collections.abc import Sequence
from hashlib import sha256
from uuid import UUID

from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.sandbox_execution import SandboxExecutionRequest


class SandboxArtifactIntegrity:
    @classmethod
    def validate(
        cls,
        request: SandboxExecutionRequest,
        *,
        expected_task_id: UUID,
        expected_artifacts: Sequence[ModuleCodeArtifact],
    ) -> str:
        if request.task_id != expected_task_id:
            raise ValueError("Sandbox task ID mismatch")

        submitted = cls._index(request.artifacts)
        expected = cls._index(expected_artifacts)

        if submitted != expected:
            raise ValueError("Sandbox artifacts do not match trusted artifacts")

        manifest = {
            "task_id": str(request.task_id),
            "artifacts": [
                artifact.model_dump(mode="json")
                for _, artifact in sorted(submitted.items())
            ],
        }
        encoded = json.dumps(
            manifest, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")

        return sha256(encoded).hexdigest()

    @staticmethod
    def _index(
        artifacts: Sequence[ModuleCodeArtifact],
    ) -> dict[str, ModuleCodeArtifact]:
        indexed: dict[str, ModuleCodeArtifact] = {}
        coder_task_ids: set[UUID] = set()

        for artifact in artifacts:
            key = str(artifact.artifact_id)
            if key in indexed or artifact.task_id in coder_task_ids:
                raise ValueError("Duplicate artifact ID or coder task ID")

            indexed[key] = artifact
            coder_task_ids.add(artifact.task_id)

        return indexed