from collections.abc import Sequence
from typing import Literal

from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


RepairStopReason = Literal["unchanged_source", "repeated_failure"]


class RepairProgressDetector:
    @staticmethod
    def _failure_signature(feedback: Sequence[RepairFeedback]) -> list[tuple[str, ...]]:
        # Task and artifact UUIDs change between repair attempts.
        return sorted(
            (item.source, item.check_name, item.file_path or "", item.message)
            for item in feedback
        )

    @classmethod
    def detect(
        cls,
        parent: ModuleCodeArtifact,
        revised: ModuleCodeArtifact,
        attempt: RepairAttempt,
        current_feedback: Sequence[RepairFeedback],
    ) -> RepairStopReason | None:
        """Compare consecutive revisions using feedback scoped to the same module."""
        if parent.artifact_id != attempt.parent_artifact_id:
            raise ValueError("Repair attempt does not reference the parent artifact")
        if parent.module_name != revised.module_name:
            raise ValueError("Repair progress requires revisions of the same module")

        if not current_feedback:
            return None

        parent_files = {file.file_path: file.content for file in parent.files}
        revised_files = {file.file_path: file.content for file in revised.files}

        if parent_files == revised_files:
            return "unchanged_source"

        if cls._failure_signature(attempt.feedback) == cls._failure_signature(current_feedback):
            return "repeated_failure"

        return None