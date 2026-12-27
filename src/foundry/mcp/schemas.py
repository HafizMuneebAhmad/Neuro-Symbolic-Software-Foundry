from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class MCPToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class MCPToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReadFileInput(MCPToolInput):
    path: Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class ReadFileOutput(MCPToolOutput):
    path: Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
    content: str
    byte_count: Annotated[int, Field(ge=0)]

class WriteFileInput(MCPToolInput):
    path: Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
    content: str


class WriteFileOutput(MCPToolOutput):
    path: Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
    byte_count: Annotated[int, Field(ge=0)]

class GitHeadOutput(MCPToolOutput):
    commit: str | None


class GitTrackedFilesOutput(MCPToolOutput):
    paths: list[str]        