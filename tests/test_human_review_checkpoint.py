import asyncio
from unittest.mock import Mock

import pytest

from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity
from foundry.memory.checkpointer import open_checkpointer
from foundry.schemas.requirements import RequirementInput


@pytest.mark.parametrize(
    ("approved", "expected_stage", "expected_status"),
    [
        (True, "completed", "completed"),
        (False, "human_review", "failed"),
    ],
)
def test_review_survives_reopen_and_consumes_one_decision(
    tmp_path, approved, expected_stage, expected_status
):
    requirement = RequirementInput(
        description="Implement an integer increment module.",
        acceptance_criteria=["Return the input plus one."],
    )
    request_id = requirement.request_id
    config = WorkflowCheckpointIdentity.thread_config(request_id)
    database = tmp_path / "review.sqlite"

    orchestrator = Mock()
    orchestrator.repair_policy.max_repair_attempts = 3
    sandbox = Mock()

    async def exercise():
        async with open_checkpointer(database) as saver:
            runner = FoundryWorkflowRunner(orchestrator, sandbox, checkpointer=saver)
            state = FoundryStateFactory.create_initial_state(requirement)
            state.update(
                current_stage="human_review",
                workflow_status="waiting_for_approval",
            )

            await runner.graph.aupdate_state(config, state, as_node="sandbox_execution")
            await runner.graph.ainvoke(None, config=config, durability="sync")

            paused = await runner.graph.aget_state(config)
            assert paused.next == ("human_review",)
            assert len(paused.interrupts) == 1
            interrupt_id = paused.interrupts[0].id

        async with open_checkpointer(database) as saver:
            runner = FoundryWorkflowRunner(orchestrator, sandbox, checkpointer=saver)

            waiting = await runner.resume(request_id)
            assert waiting["human_approved"] is None
            assert waiting["workflow_status"] == "waiting_for_approval"

            still_paused = await runner.graph.aget_state(config)
            assert still_paused.interrupts[0].id == interrupt_id

            final = await runner.submit_review(request_id, approved=approved)
            assert final["human_approved"] is approved
            assert final["current_stage"] == expected_stage
            assert final["workflow_status"] == expected_status

            with pytest.raises(ValueError, match="No pending human review"):
                await runner.submit_review(request_id, approved=approved)

    asyncio.run(exercise())