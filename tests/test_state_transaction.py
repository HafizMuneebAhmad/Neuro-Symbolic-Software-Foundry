import pytest

from foundry.graph.state_transaction import (
    StateTransaction,
    StateTransactionError
)

from foundry.graph.state_factory import FoundryStateFactory
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.agent_task import AgentTask, AgentRole


@pytest.fixture
def state():

    return FoundryStateFactory.create_initial_state(
        RequirementInput(
            description="Build a secure authentication system",
            acceptance_criteria=["Secure authentication"]
        )
    )


def create_task():

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement authentication module",
        input_data={}
    )


def test_valid_transaction(state):

    updated = StateTransaction.apply(
        state,
        {"retry_count": 1}
    )

    assert updated["retry_count"] == 1
    assert state["retry_count"] == 0


def test_invalid_transaction_rollback(state):

    with pytest.raises(StateTransactionError):

        StateTransaction.apply(
            state,
            {"retry_count": -1}
        )

    assert state["retry_count"] == 0


def test_error_reducer(state):

    updated = StateTransaction.apply(
        state,
        {"errors": ["Execution failed"]}
    )

    assert updated["errors"] == ["Execution failed"]
    assert state["errors"] == []


def test_unknown_field_rejected(state):

    with pytest.raises(StateTransactionError):

        StateTransaction.apply(
            state,
            {"invalid_field": True}
        )


def test_batch_transaction(state):

    updated = StateTransaction.apply_batch(
        state,
        [
            {"retry_count": 1},
            {"errors": ["Retry initiated"]}
        ]
    )

    assert updated["retry_count"] == 1
    assert updated["errors"] == ["Retry initiated"]


def test_independent_task_updates(state):

    task1 = create_task()
    task2 = create_task()

    updated = StateTransaction.apply_batch(
        state,
        [
            {"tasks": {str(task1.task_id): task1}},
            {"tasks": {str(task2.task_id): task2}}
        ]
    )

    assert len(updated["tasks"]) == 2
    assert state["tasks"] == {}


def test_conflicting_scalar_updates(state):

    with pytest.raises(StateTransactionError):

        StateTransaction.apply_batch(
            state,
            [
                {"retry_count": 1},
                {"retry_count": 2}
            ]
        )


def test_conflicting_task_updates(state):

    task = create_task()

    modified = task.model_copy(
        update={"retry_count": 1}
    )

    with pytest.raises(StateTransactionError):

        StateTransaction.apply_batch(
            state,
            [
                {"tasks": {str(task.task_id): task}},
                {"tasks": {str(task.task_id): modified}}
            ]
        )


def test_failed_batch_rollback(state):

    with pytest.raises(StateTransactionError):

        StateTransaction.apply_batch(
            state,
            [
                {"errors": ["Test error"]},
                {"retry_count": -1}
            ]
        )

    assert state["errors"] == []
    assert state["retry_count"] == 0