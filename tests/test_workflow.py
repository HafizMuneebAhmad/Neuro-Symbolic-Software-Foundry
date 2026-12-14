import pytest

from foundry.graph.workflow import (
    WorkflowStage,
    WorkflowStatus,
    StateTransitionManager
)


def test_valid_stage_transition():

    assert StateTransitionManager.validate_stage_transition(
        WorkflowStage.INITIALIZATION,
        WorkflowStage.ARCHITECTURE
    )


def test_invalid_stage_transition():

    with pytest.raises(ValueError):

        StateTransitionManager.validate_stage_transition(
            WorkflowStage.INITIALIZATION,
            WorkflowStage.CODING
        )


def test_verification_retry_transition():

    assert StateTransitionManager.validate_stage_transition(
        WorkflowStage.VERIFICATION,
        WorkflowStage.CODING
    )


def test_completed_stage_is_terminal():

    with pytest.raises(ValueError):

        StateTransitionManager.validate_stage_transition(
            WorkflowStage.COMPLETED,
            WorkflowStage.CODING
        )


def test_valid_status_transition():

    assert StateTransitionManager.validate_status_transition(
        WorkflowStatus.INITIALIZED,
        WorkflowStatus.RUNNING
    )


def test_waiting_approval_transition():

    assert StateTransitionManager.validate_status_transition(
        WorkflowStatus.RUNNING,
        WorkflowStatus.WAITING_FOR_APPROVAL
    )


def test_failed_status_is_terminal():

    with pytest.raises(ValueError):

        StateTransitionManager.validate_status_transition(
            WorkflowStatus.FAILED,
            WorkflowStatus.RUNNING
        )


def test_completed_status_is_terminal():

    with pytest.raises(ValueError):

        StateTransitionManager.validate_status_transition(
            WorkflowStatus.COMPLETED,
            WorkflowStatus.RUNNING
        )