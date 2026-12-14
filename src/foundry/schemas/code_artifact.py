from uuid import UUID, uuid4
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from foundry.schemas.base import FoundryBaseModel


class GeneratedFile(FoundryBaseModel):
    file_path: str = Field(min_length=1)

    content: Annotated[
        str,
        StringConstraints(strip_whitespace=False)
    ]


class ModuleCodeDraft(FoundryBaseModel):
    files: list[GeneratedFile] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_files(self) -> "ModuleCodeDraft":
        paths = [
            file.file_path
            for file in self.files
        ]

        if len(paths) != len(set(paths)):
            raise ValueError("Duplicate generated file paths")

        return self


class ModuleCodeArtifact(ModuleCodeDraft):
    artifact_id: UUID = Field(default_factory=uuid4)
    task_id: UUID
    module_name: str = Field(min_length=2)