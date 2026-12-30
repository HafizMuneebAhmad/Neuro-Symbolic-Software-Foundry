from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from foundry.graph.state import FoundryState
from foundry.schemas.github_events import CommitSHA


class GitHubRunBinding(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    request_id: UUID
    installation_id: int = Field(gt=0)
    repository_id: int = Field(gt=0)
    base_branch: str
    commit_sha: CommitSHA
    event_name: Literal["push", "pull_request", "issues"]
    pull_request_number: int | None = Field(default=None, gt=0)


@dataclass(frozen=True)
class BoundWorkflowRun:
    binding: GitHubRunBinding
    state: FoundryState