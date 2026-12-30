import hmac
import os

from foundry.core.github_config import GitHubAppConfig


class WebhookSignatureError(ValueError):
    pass


class GitHubWebhookVerifier:
    def __init__(self, config: GitHubAppConfig) -> None:
        env_name = config.webhook_secret_env
        secret = os.environ.get(env_name)

        if not secret or not secret.strip():
            raise ValueError(f"GitHub webhook secret is missing from {env_name}.")

        self._secret = secret.encode("utf-8")

    def verify(self, body: bytes, signature_header: str | None) -> None:
        if not signature_header or not signature_header.isascii():
            raise WebhookSignatureError("Invalid webhook signature.")

        digest = hmac.digest(self._secret, body, "sha256")
        expected = f"sha256={digest.hex()}"

        if not hmac.compare_digest(expected, signature_header):
            raise WebhookSignatureError("Invalid webhook signature.")