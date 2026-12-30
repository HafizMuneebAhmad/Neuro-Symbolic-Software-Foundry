from typing import Annotated

from pydantic import AliasPath, BaseModel, ConfigDict, Field


PositiveID = Annotated[int, Field(gt=0)]
NonEmptyText = Annotated[str, Field(min_length=1)]
CommitSHA = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]


class GitHubEvent(BaseModel):
    # GitHub sends additional fields beyond those used by Foundry.
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)

    installation_id: PositiveID = Field(validation_alias=AliasPath("installation", "id"))
    repository_id: PositiveID = Field(validation_alias=AliasPath("repository", "id"))
    full_name: NonEmptyText = Field(validation_alias=AliasPath("repository", "full_name"))


class PushEvent(GitHubEvent):
    ref: NonEmptyText
    before: CommitSHA
    after: CommitSHA
    deleted: bool

    @property
    def branch(self) -> str | None:
        if self.ref.startswith("refs/heads/"):
            return self.ref.removeprefix("refs/heads/")
        return None


class PullRequestEvent(GitHubEvent):
    action: NonEmptyText
    number: PositiveID
    base_branch: NonEmptyText = Field(
        validation_alias=AliasPath("pull_request", "base", "ref")
    )
    head_sha: CommitSHA = Field(
        validation_alias=AliasPath("pull_request", "head", "sha")
    )


class IssueEvent(GitHubEvent):
    action: NonEmptyText
    number: PositiveID = Field(validation_alias=AliasPath("issue", "number"))
    title: NonEmptyText = Field(validation_alias=AliasPath("issue", "title"))
    body: str | None = Field(validation_alias=AliasPath("issue", "body"))