from unittest.mock import patch

import pytest

from foundry.core.github_auth import GitHubAppAuthenticator
from foundry.core.github_config import GitHubAppConfig


def test_uses_configured_installation_and_closes_client(monkeypatch):
    config = GitHubAppConfig(
        app_id=101,
        installation_id=202,
        private_key_env="TEST_FOUNDRY_KEY",
    )
    monkeypatch.setenv("TEST_FOUNDRY_KEY", "test-key")

    with (
        patch("foundry.core.github_auth.Auth.AppAuth") as app_auth,
        patch("foundry.core.github_auth.Github") as github,
    ):
        with GitHubAppAuthenticator(config).open_client() as client:
            assert client is github.return_value.__enter__.return_value

        app_auth.assert_called_once_with(101, "test-key")
        installation_auth = app_auth.return_value.get_installation_auth
        installation_auth.assert_called_once_with(202)
        github.assert_called_once_with(auth=installation_auth.return_value)
        github.return_value.__exit__.assert_called_once_with(None, None, None)


def test_missing_private_key_fails_before_client_creation(monkeypatch):
    config = GitHubAppConfig(app_id=101, installation_id=202)
    monkeypatch.delenv(config.private_key_env, raising=False)

    with patch("foundry.core.github_auth.Auth.AppAuth") as app_auth:
        with pytest.raises(ValueError, match=config.private_key_env):
            with GitHubAppAuthenticator(config).open_client():
                pytest.fail("Client opened without a private key.")

        app_auth.assert_not_called()