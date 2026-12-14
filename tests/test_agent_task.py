
import pytest

from uuid import uuid4
from pydantic import ValidationError

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)


def test_agent_task_creation():

    task = AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={"language": "python"}
    )

    assert task.status == TaskStatus.PENDING
    assert task.retry_count == 0
    assert task.task_id is not None


def test_invalid_retry_count():

    with pytest.raises(ValidationError):

        AgentTask(
            assigned_to=AgentRole.CODER,
            description="Implement authentication module",
            input_data={},
            retry_count=-1
        )


def test_self_dependency_rejected():

    task_id = uuid4()

    with pytest.raises(ValidationError):

        AgentTask(
            task_id=task_id,
            assigned_to=AgentRole.VERIFIER,
            description="Verify authentication module",
            input_data={},
            dependencies=[task_id]
        )


def test_duplicate_dependencies_rejected():

    dependency_id = uuid4()

    with pytest.raises(ValidationError):

        AgentTask(
            assigned_to=AgentRole.CODER,
            description="Implement authentication module",
            input_data={},
            dependencies=[dependency_id, dependency_id]
        )
