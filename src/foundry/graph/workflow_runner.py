from typing import cast
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver

from foundry.core.orchestrator import FoundryOrchestrator
from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow_graph import FoundryWorkflowGraph
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.requirements import RequirementInput
from langgraph.types import Command


class FoundryWorkflowRunner:
    def __init__(
        self,
        orchestrator: FoundryOrchestrator,
        sandbox_service: SandboxExecutionService,
        *,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> None:
        self._checkpointer = checkpointer
        budget = orchestrator.repair_policy.max_repair_attempts
        self._recursion_limit = max(25, 10 + 3 * budget)

        self.graph = FoundryWorkflowGraph(
            orchestrator=orchestrator,
            sandbox_service=sandbox_service,
        ).build(checkpointer=checkpointer)

    def _config(self, request_id: UUID) -> RunnableConfig:
        config = WorkflowCheckpointIdentity.thread_config(request_id)
        config["recursion_limit"] = self._recursion_limit
        return config

    async def run(self, requirement: RequirementInput) -> FoundryState:
        config = self._config(requirement.request_id)
        initial = FoundryStateFactory.create_initial_state(requirement)

        if self._checkpointer is None:
            result = await self.graph.ainvoke(initial, config=config)
        else:
            if await self._checkpointer.aget_tuple(config) is not None:
                raise ValueError("Workflow already exists. Use resume(request_id).")

            result = await self.graph.ainvoke(
                initial,
                config=config,
                durability="sync",
            )

        state = cast(FoundryState, result)
        FoundryStateValidator.validate(state)
        return state

    async def resume(self, request_id: UUID) -> FoundryState:
        if self._checkpointer is None:
            raise ValueError("Resume requires a checkpointer")

        config = self._config(request_id)
        if await self._checkpointer.aget_tuple(config) is None:
            raise LookupError(f"No checkpoint for request {request_id}")

        snapshot = await self.graph.aget_state(config)

        WorkflowCheckpointIdentity.checkpoint_config(request_id, snapshot.config)

        if snapshot.next and not snapshot.interrupts:
            result = await self.graph.ainvoke(
                None,
                config=config,
                durability="sync",
            )
        else:
            result = snapshot.values

        state = cast(FoundryState, result)
        FoundryStateValidator.validate(state)
        return state
        
    async def submit_review(
        self,
        request_id: UUID,
        *,
        approved: bool,
    ) -> FoundryState:
        if self._checkpointer is None:
            raise ValueError("Human review requires a checkpointer")
        if type(approved) is not bool:
            raise ValueError("approved must be True or False")

        config = self._config(request_id)
        snapshot = await self.graph.aget_state(config)

        if snapshot.next != ("human_review",) or len(snapshot.interrupts) != 1:
            raise ValueError("No pending human review for this request")

        pending = snapshot.interrupts[0]
        expected = {"kind": "human_review", "request_id": str(request_id)}
        if pending.value != expected:
            raise ValueError("Human review identity mismatch")

        await self.graph.ainvoke(
            Command(resume={pending.id: approved}),
            config=config,
            durability="sync",
        )

        final = await self.graph.aget_state(config)
        state = cast(FoundryState, final.values)
        FoundryStateValidator.validate(state)
        return state

    async def retry_failed(self, request_id: UUID, *, stage: str) -> FoundryState:
        if self._checkpointer is None:
            raise ValueError('Retry requires persistent checkpoints')
        from foundry.graph.failed_recovery import recovery_points
        points = await recovery_points(self.graph, request_id)
        if stage not in points:
            raise ValueError('No eligible checkpoint for this stage. Rejected reviews cannot be retried.')
        config = dict(points[stage])
        config['recursion_limit'] = self._recursion_limit
        result = await self.graph.ainvoke(None, config=config, durability='sync')
        state = cast(FoundryState, result)
        FoundryStateValidator.validate(state)
        return state
