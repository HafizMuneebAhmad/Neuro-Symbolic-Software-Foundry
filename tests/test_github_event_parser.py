import hmac
import json

import pytest
from pydantic import ValidationError

from foundry.core.github_config import GitHubAppConfig
from foundry.core.github_event_parser import GitHubEventParser
from foundry.core.github_webhook_signature import (
    GitHubWebhookVerifier,
    WebhookSignatureError,
)
from foundry.schemas.github_events import IssueEvent, PullRequestEvent, PushEvent


SECRET = "local-parser-test-secret"
SHA = "a" * 40


@pytest.fixture
def parser(monkeypatch):
    config = GitHubAppConfig(app_id=101, installation_id=202)
    monkeypatch.setenv(config.webhook_secret_env, SECRET)
    return GitHubEventParser(GitHubWebhookVerifier(config))


def parse_signed(parser, event_name, fields):
    payload = {
        "installation": {"id": 202},
        "repository": {"id": 4201, "full_name": "foundry-team/demo"},
        **fields,
    }
    body = json.dumps(payload).encode("utf-8")
    signature = hmac.digest(SECRET.encode(), body, "sha256").hex()
    return parser.parse(
        event_name=event_name,
        body=body,
        signature_header=f"sha256={signature}",
    )


@pytest.mark.parametrize(
    ("ref", "branch"),
    [
        ("refs/heads/release/v1", "release/v1"),
        ("refs/tags/v1", None),
    ],
)
def test_push_preserves_ref_type(parser, ref, branch):
    event = parse_signed(
        parser,
        "push",
        {"ref": ref, "before": "0" * 40, "after": SHA, "deleted": False},
    )

    assert isinstance(event, PushEvent)
    assert (event.branch, event.after, event.repository_id) == (branch, SHA, 4201)


def test_pull_request_uses_base_branch_and_head_sha(parser):
    event = parse_signed(parser, "pull_request", {
        "action": "synchronize",
        "number": 7,
        "pull_request": {
            "base": {"ref": "main", "sha": "b" * 40},
            "head": {"ref": "feature/parser", "sha": SHA},
        },
    })

    assert isinstance(event, PullRequestEvent)
    assert (event.number, event.base_branch, event.head_sha) == (7, "main", SHA)


def test_issue_accepts_null_body(parser):
    event = parse_signed(parser, "issues", {
        "action": "opened",
        "issue": {"number": 12, "title": "Fix parser", "body": None},
    })

    assert isinstance(event, IssueEvent)
    assert (event.number, event.title, event.body) == (12, "Fix parser", None)


def test_signature_is_checked_before_json_parsing(parser):
    with pytest.raises(WebhookSignatureError):
        parser.parse(event_name="push", body=b"invalid JSON", signature_header=None)


def test_signed_incomplete_payload_is_rejected(parser):
    with pytest.raises(ValidationError):
        parse_signed(parser, "pull_request", {"action": "opened", "number": 7})