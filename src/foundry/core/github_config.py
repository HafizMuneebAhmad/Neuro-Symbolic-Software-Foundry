from typing import Annotated

from pydantic import Field

from foundry.schemas.base import FoundryBaseModel


PositiveID = Annotated[int, Field(strict=True, gt=0)]
ConfigText = Annotated[str, Field(min_length=1)]
EnvVarName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]


class GitHubAppConfig(FoundryBaseModel):
    app_id: PositiveID
    installation_id: PositiveID
    private_key_env: EnvVarName = "FOUNDRY_GITHUB_PRIVATE_KEY"
    webhook_secret_env: EnvVarName = "FOUNDRY_GITHUB_WEBHOOK_SECRET"


class GitHubRepositoryConfig(FoundryBaseModel):
    owner: ConfigText
    name: ConfigText
    base_branch: ConfigText
    allow_auto_merge: bool = Field(default=False, strict=True)


class GitHubConfig(FoundryBaseModel):
    app: GitHubAppConfig
    repository: GitHubRepositoryConfig