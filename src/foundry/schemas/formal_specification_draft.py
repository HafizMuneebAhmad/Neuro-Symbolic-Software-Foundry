from pydantic import Field

from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.formal_specification import FormalConstraint


class FormalSpecificationDraft(FoundryBaseModel):
    constraints: list[FormalConstraint] = Field(min_length=1)