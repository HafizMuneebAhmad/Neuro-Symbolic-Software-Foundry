
import pytest

from uuid import uuid4
from pydantic import ValidationError

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)
from foundry.schemas.agent_task import AgentRole


def test_successful_result():

    result = AgentResult(
        task_id=uuid4(),
        agent=AgentRole.CODER,
        status=AgentResultStatus.SUCCESS,
        output_data={"generated_file": "auth.py"},
        execution_time_ms=125.5
    )

    assert result.status == AgentResultStatus.SUCCESS
    assert result.error_message is None


def test_failed_result():

    result = AgentResult(
        task_id=uuid4(),
        agent=AgentRole.VERIFIER,
        status=AgentResultStatus.FAILURE,
        error_message="Verification failed",
        execution_time_ms=80
    )

    assert result.error_message == "Verification failed"


def test_failure_requires_error():

    with pytest.raises(ValidationError):

        AgentResult(
            task_id=uuid4(),
            agent=AgentRole.VERIFIER,
            status=AgentResultStatus.FAILURE,
            execution_time_ms=50
        )


def test_success_cannot_have_error():

    with pytest.raises(ValidationError):

        AgentResult(
            task_id=uuid4(),
            agent=AgentRole.CODER,
            status=AgentResultStatus.SUCCESS,
            error_message="Unexpected error",
            execution_time_ms=50
        )


def test_negative_execution_time_rejected():

    with pytest.raises(ValidationError):

        AgentResult(
            task_id=uuid4(),
            agent=AgentRole.CODER,
            status=AgentResultStatus.SUCCESS,
            execution_time_ms=-10
        )
