import pytest
from pydantic import ValidationError

from foundry.core.github_config import GitHubAppConfig, GitHubConfig


def test_loads_nested_github_config():
    config = GitHubConfig.model_validate(
        {
            "app": {"app_id": 101, "installation_id": 202},
            "repository": {
                "owner": "foundry-team",
                "name": "software-foundry",
                "base_branch": "main",
            },
        }
    )

    assert config.repository.base_branch == "main"
    assert config.app.private_key_env == "FOUNDRY_GITHUB_PRIVATE_KEY"
    assert config.app.webhook_secret_env == "FOUNDRY_GITHUB_WEBHOOK_SECRET"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("app_id", True),
        ("installation_id", 0),
        ("private_key_env", "invalid env name"),
        ("webhook_secret", "unexpected-inline-value"),
    ],
)
def test_rejects_invalid_app_configuration(field, value):
    payload = {"app_id": 101, "installation_id": 202}
    payload[field] = value

    with pytest.raises(ValidationError) as error:
        GitHubAppConfig.model_validate(payload)

    assert error.value.errors()[0]["loc"] == (field,)