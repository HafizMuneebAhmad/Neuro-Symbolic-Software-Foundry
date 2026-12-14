from enum import Enum

from pydantic import Field, field_validator

from .base import FoundryBaseModel

from uuid import UUID, uuid4

from pydantic import Field, model_validator


class ConstraintType(str, Enum):
    PRECONDITION = "precondition"
    POSTCONDITION = "postcondition"
    INVARIANT = "invariant"
    GENERAL = "general"


class FormalConstraint(FoundryBaseModel):

    constraint_id: str = Field(min_length=3)

    description: str = Field(min_length=10)

    expression: str = Field(min_length=1)

    constraint_type: ConstraintType

    variables: list[str] = Field(default_factory=list)

    @field_validator("expression")
    @classmethod
    def validate_expression(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Expression cannot be empty")

        return value

    @field_validator("variables")
    @classmethod
    def validate_variables(cls, values: list[str]) -> list[str]:

        if len(values) != len(set(values)):
            raise ValueError("Duplicate variables are not allowed")

        return values


class FormalSpecification(FoundryBaseModel):

    specification_id: UUID = Field(default_factory=uuid4)

    task_id: UUID

    constraints: list[FormalConstraint] = Field(min_length=1)

    solver: str = "z3"

    logic_theory: str = "QF_LIA"

    @model_validator(mode="after")
    def validate_specification(self):

        constraint_ids = [
            constraint.constraint_id
            for constraint in self.constraints
        ]

        if len(constraint_ids) != len(set(constraint_ids)):
            raise ValueError("Duplicate constraint IDs")

        return self
