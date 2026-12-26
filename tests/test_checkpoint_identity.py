from uuid import uuid4

import pytest

from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity


def test_thread_config_is_stable_and_does_not_pin_a_checkpoint():
    request_id = uuid4()

    config = WorkflowCheckpointIdentity.thread_config(request_id)

    assert config == {"configurable": {"thread_id": str(request_id)}}
    assert WorkflowCheckpointIdentity.thread_config(request_id) == config
    assert WorkflowCheckpointIdentity.thread_config(uuid4()) != config


def test_selects_exact_checkpoint_and_preserves_namespace():
    request_id = uuid4()
    snapshot = {
        "configurable": {
            "thread_id": str(request_id),
            "checkpoint_ns": "repair:branch-1",
            "checkpoint_id": "checkpoint-002",
        }
    }

    selected = WorkflowCheckpointIdentity.checkpoint_config(request_id, snapshot)

    assert selected == snapshot
    assert selected["configurable"] is not snapshot["configurable"]


def test_rejects_foreign_thread_and_missing_checkpoint_id():
    request_id = uuid4()
    foreign = {
        "configurable": {
            "thread_id": str(uuid4()),
            "checkpoint_id": "checkpoint-002",
        }
    }

    with pytest.raises(ValueError, match="different workflow thread"):
        WorkflowCheckpointIdentity.checkpoint_config(request_id, foreign)

    with pytest.raises(ValueError, match="missing its checkpoint ID"):
        WorkflowCheckpointIdentity.checkpoint_config(
            request_id,
            WorkflowCheckpointIdentity.thread_config(request_id),
        )