from foundry.core.github_webhook_signature import GitHubWebhookVerifier
from foundry.schemas.github_events import IssueEvent, PullRequestEvent, PushEvent


ParsedEvent = PushEvent | PullRequestEvent | IssueEvent


class GitHubEventParser:
    def __init__(self, verifier: GitHubWebhookVerifier) -> None:
        self.verifier = verifier

    def parse(
        self,
        *,
        event_name: str,
        body: bytes,
        signature_header: str | None,
    ) -> ParsedEvent:
        self.verifier.verify(body, signature_header)

        match event_name:
            case "push":
                return PushEvent.model_validate_json(body)
            case "pull_request":
                return PullRequestEvent.model_validate_json(body)
            case "issues":
                return IssueEvent.model_validate_json(body)
            case _:
                raise ValueError(f"Unsupported GitHub event: {event_name}")