import asyncio
from unittest.mock import AsyncMock

import pytest

from foundry.core.github_dispatcher import GitHubWorkflowDispatcher
from foundry.core.github_target import ValidatedGitHubTarget
from foundry.schemas.github_events import IssueEvent, PullRequestEvent, PushEvent
from foundry.schemas.requirements import RequirementInput

from unittest.mock import Mock
from uuid import uuid4

from github import Github

@pytest.fixture
def setup_dispatcher():
    requirement = RequirementInput(
        description="Implement integer addition for the calculator.",
        acceptance_criteria=["Adding 2 and 3 returns 5."],
    )
    runner = AsyncMock()
    runner.run.return_value = {"requirement": requirement}

    target = ValidatedGitHubTarget(
        repository_id=4201,
        full_name="foundry-team/demo",
        branch="main",
    )
    client = Mock(spec=Github)
    branch = client.get_repo.return_value.get_branch.return_value
    branch.name = "main"
    branch.commit.sha = "c" * 40

    dispatcher = GitHubWorkflowDispatcher(
        runner,
        target,
        installation_id=202,
        github_client=client,
    )
    return dispatcher, runner, requirement


def make_event(model, fields):
    return model.model_validate({
        "installation": {"id": 202},
        "repository": {"id": 4201, "full_name": "foundry-team/demo"},
        **fields,
    })


@pytest.mark.parametrize(
    ("model", "fields", "should_run"),
    [
        (PushEvent, {
            "ref": "refs/heads/main", "before": "a" * 40,
            "after": "b" * 40, "deleted": False,
        }, True),
        (PushEvent, {
            "ref": "refs/heads/main", "before": "a" * 40,
            "after": "0" * 40, "deleted": True,
        }, False),
        (PushEvent, {
            "ref": "refs/tags/main", "before": "0" * 40,
            "after": "b" * 40, "deleted": False,
        }, False),
        (PullRequestEvent, {
            "action": "synchronize", "number": 7,
            "pull_request": {"base": {"ref": "main"}, "head": {"sha": "b" * 40}},
        }, True),
        (PullRequestEvent, {
            "action": "opened", "number": 7,
            "pull_request": {"base": {"ref": "dev"}, "head": {"sha": "b" * 40}},
        }, False),
        (IssueEvent, {
            "action": "opened",
            "issue": {"number": 4, "title": "Add calculator", "body": None},
        }, True),
        (IssueEvent, {
            "action": "closed",
            "issue": {"number": 4, "title": "Add calculator", "body": None},
        }, False),
    ],
    ids=["push", "deleted-branch", "tag", "pr-sync", "pr-other-base", "issue", "closed"],
)
def test_routes_event(setup_dispatcher, model, fields, should_run):
    dispatcher, runner, requirement = setup_dispatcher
    event = make_event(model, fields)

    result = asyncio.run(dispatcher.dispatch(event, requirement))

    if should_run:
        runner.run.assert_awaited_once_with(requirement)
        assert result is runner.run.return_value
    else:
        runner.run.assert_not_awaited()
        assert result is None


@pytest.mark.parametrize(
    "identity",
    [
        {"installation": {"id": 999}},
        {"repository": {"id": 999, "full_name": "foundry-team/demo"}},
    ],
    ids=["wrong-installation", "wrong-repository-id"],
)
def test_identity_mismatch_stops_dispatch(setup_dispatcher, identity):
    dispatcher, runner, requirement = setup_dispatcher
    event = make_event(IssueEvent, {
        "action": "opened",
        "issue": {"number": 4, "title": "Add calculator", "body": None},
        **identity,
    })

    with pytest.raises(ValueError):
        asyncio.run(dispatcher.dispatch(event, requirement))

    runner.run.assert_not_awaited()

@pytest.mark.parametrize(
    ("model", "fields", "event_name", "expected_sha"),
    [
        (
            PushEvent,
            {
                "ref": "refs/heads/main",
                "before": "a" * 40,
                "after": "b" * 40,
                "deleted": False,
            },
            "push",
            "b" * 40,
        ),
        (
            PullRequestEvent,
            {
                "action": "opened",
                "number": 7,
                "pull_request": {
                    "base": {"ref": "main", "sha": "a" * 40},
                    "head": {"sha": "d" * 40},
                },
            },
            "pull_request",
            "d" * 40,
        ),
        (
            IssueEvent,
            {
                "action": "opened",
                "issue": {"number": 4, "title": "Add calculator", "body": None},
            },
            "issues",
            "c" * 40,
        ),
    ],
    ids=["push-after", "pr-head", "issue-base"],
)
def test_run_binds_exact_commit(
    setup_dispatcher, model, fields, event_name, expected_sha
):
    dispatcher, runner, requirement = setup_dispatcher
    event = make_event(model, fields)

    run = asyncio.run(dispatcher.dispatch_bound(event, requirement))

    assert run is not None
    assert run.state is runner.run.return_value
    assert run.binding.request_id == requirement.request_id
    assert run.binding.repository_id == 4201
    assert run.binding.event_name == event_name
    assert run.binding.commit_sha == expected_sha


def test_result_from_another_request_is_rejected(setup_dispatcher):
    dispatcher, runner, requirement = setup_dispatcher
    runner.run.return_value = {
        "requirement": requirement.model_copy(update={"request_id": uuid4()})
    }
    event = make_event(PushEvent, {
        "ref": "refs/heads/main",
        "before": "a" * 40,
        "after": "b" * 40,
        "deleted": False,
    })

    with pytest.raises(ValueError, match="different request"):
        asyncio.run(dispatcher.dispatch_bound(event, requirement))    