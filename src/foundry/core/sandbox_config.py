from pydantic import Field

from foundry.schemas.base import FoundryBaseModel


class SandboxResourceLimits(FoundryBaseModel):
    timeout_seconds: float = Field(
        default=30.0, strict=True, gt=0, allow_inf_nan=False
    )
    cpu_cores: float = Field(
        default=1.0, strict=True, gt=0, allow_inf_nan=False
    )
    memory_bytes: int = Field(default=256 * 1024**2, strict=True, gt=0)
    max_processes: int = Field(default=64, strict=True, gt=0)
    max_output_bytes_per_stream: int = Field(
        default=64 * 1024, strict=True, gt=0
    )


class SandboxConfig(FoundryBaseModel):
    image: str = Field(min_length=1)
    #image="foundry-sandbox:local"
    limits: SandboxResourceLimits = Field(default_factory=SandboxResourceLimits)