
from uuid import UUID, uuid4
from pydantic import Field, field_validator

from .base import FoundryBaseModel


class RequirementInput(FoundryBaseModel):

    request_id: UUID = Field(default_factory=uuid4)

    description: str = Field(min_length=20)

    target_language: str = "python"

    constraints: list[str] = Field(default_factory=list)

    acceptance_criteria: list[str] = Field(min_length=1)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Requirement description cannot be empty")
        return value

    @field_validator("constraints", "acceptance_criteria")
    @classmethod
    def validate_list_items(cls, values: list[str]) -> list[str]:
        if any(not item.strip() for item in values):
            raise ValueError("List items cannot be empty")
        return values
