import os
from collections.abc import Iterator
from contextlib import contextmanager

from github import Auth, Github

from foundry.core.github_config import GitHubAppConfig


class GitHubAppAuthenticator:
    def __init__(self, config: GitHubAppConfig) -> None:
        self.config = config

    @contextmanager
    def open_client(self) -> Iterator[Github]:
        env_name = self.config.private_key_env
        private_key = os.environ.get(env_name)

        if not private_key or not private_key.strip():
            raise ValueError(f"GitHub App private key is missing from {env_name}.")

        app_auth = Auth.AppAuth(self.config.app_id, private_key)
        installation_auth = app_auth.get_installation_auth(
            self.config.installation_id
        )

        with Github(auth=installation_auth) as client:
            yield client