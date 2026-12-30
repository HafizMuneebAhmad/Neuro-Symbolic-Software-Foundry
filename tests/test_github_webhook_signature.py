import pytest

from foundry.core.github_config import GitHubAppConfig
from foundry.core.github_webhook_signature import (
    GitHubWebhookVerifier,
    WebhookSignatureError,
)


SIGNATURE = (
    "sha256=757107ea0eb2509fc211221cce984b8a"
    "37570b6d7586c22c46f4379c8b043e17"
)


@pytest.fixture
def verifier(monkeypatch):
    config = GitHubAppConfig(
        app_id=101,
        installation_id=202,
        webhook_secret_env="TEST_FOUNDRY_WEBHOOK_SECRET",
    )
    monkeypatch.setenv(config.webhook_secret_env, "It's a Secret to Everybody")
    return GitHubWebhookVerifier(config)


def test_accepts_official_github_signature(verifier):
    verifier.verify(b"Hello, World!", SIGNATURE)


@pytest.mark.parametrize(
    ("body", "header"),
    [
        (b"Hello, World!\n", SIGNATURE),
        (b"Hello, World!", None),
        (b"Hello, World!", "sha256=" + "0" * 64),
    ],
    ids=["modified-body", "missing-header", "wrong-digest"],
)
def test_rejects_unverified_delivery(verifier, body, header):
    with pytest.raises(WebhookSignatureError):
        verifier.verify(body, header)