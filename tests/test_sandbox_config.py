import pytest
from pydantic import ValidationError

from foundry.core.sandbox_config import SandboxConfig, SandboxResourceLimits


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timeout_seconds", 0),
        ("cpu_cores", float("inf")),
        ("memory_bytes", -1),
        ("max_processes", True),
        ("max_output_bytes_per_stream", 0),
    ],
)
def test_rejects_invalid_resource_limits(field, value):
    with pytest.raises(ValidationError) as exc:
        SandboxResourceLimits(**{field: value})

    assert exc.value.errors()[0]["loc"] == (field,)


def test_config_accepts_explicit_limits():
    config = SandboxConfig(
        image="foundry-sandbox:test",
        limits=SandboxResourceLimits(cpu_cores=0.5, timeout_seconds=5),
    )

    assert config.limits.cpu_cores == 0.5
    assert config.limits.timeout_seconds == 5