import pytest

from pydantic import ValidationError

from foundry.core.config import (
    ExecutionPolicy,
    OrchestratorConfig,
    OrchestratorConfigFactory
)

from foundry.schemas.agent_task import AgentRole


def test_default_execution_policy():

    policy = ExecutionPolicy()

    assert policy.max_retries == 3
    assert policy.timeout_seconds == 120


def test_negative_retries_rejected():

    with pytest.raises(ValidationError):

        ExecutionPolicy(max_retries=-1)


def test_invalid_timeout_rejected():

    with pytest.raises(ValidationError):

        ExecutionPolicy(timeout_seconds=0)


def test_exponential_backoff():

    policy = ExecutionPolicy()

    assert policy.calculate_retry_delay(1) == 2
    assert policy.calculate_retry_delay(2) == 4
    assert policy.calculate_retry_delay(3) == 8


def test_maximum_retry_delay():

    policy = ExecutionPolicy(
        retry_delay_seconds=10,
        backoff_multiplier=2,
        max_retry_delay_seconds=30
    )

    assert policy.calculate_retry_delay(5) == 30


def test_invalid_retry_attempt():

    with pytest.raises(ValueError):

        ExecutionPolicy().calculate_retry_delay(0)


def test_default_agent_policy():

    config = OrchestratorConfig()

    policy = config.get_agent_policy(AgentRole.CODER)

    assert policy.timeout_seconds == 120


def test_custom_agent_policy():

    config = OrchestratorConfigFactory.create_default()

    policy = config.get_agent_policy(AgentRole.CODER)

    assert policy.timeout_seconds == 300


def test_independent_policy_instances():

    config = OrchestratorConfig()

    policy = config.get_agent_policy(AgentRole.CODER)

    policy.max_retries = 5

    assert config.default_policy.max_retries == 3


def test_invalid_concurrency():

    with pytest.raises(ValidationError):

        OrchestratorConfig(max_concurrent_agents=0)


def test_invalid_delay_configuration():

    with pytest.raises(ValidationError):

        ExecutionPolicy(
            retry_delay_seconds=100,
            max_retry_delay_seconds=60
        )