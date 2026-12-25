from foundry.agents.coder_output_validator import CoderOutputValidator
from foundry.schemas.architecture import ModuleSpec
from foundry.schemas.artifact_revision import ArtifactRevision
from foundry.schemas.code_artifact import ModuleCodeArtifact


class RepairedArtifactValidator:
    @staticmethod
    def validate(
        revision: ArtifactRevision,
        artifact: ModuleCodeArtifact,
        module: ModuleSpec,
        target_language: str,
    ) -> dict[str, list[str]]:
        if artifact.artifact_id != revision.artifact_id:
            raise ValueError("Artifact ID does not match the recorded revision")

        if artifact.task_id != revision.task_id:
            raise ValueError("Artifact task ID does not match the recorded repair task")

        if revision.module_name != module.name:
            raise ValueError("Revision does not belong to the declared module")

        return CoderOutputValidator.validate(module, artifact, target_language)