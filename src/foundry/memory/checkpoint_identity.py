from uuid import UUID

from langchain_core.runnables import RunnableConfig


class WorkflowCheckpointIdentity:
    @staticmethod
    def thread_config(request_id: UUID) -> RunnableConfig:
        return {"configurable": {"thread_id": str(request_id)}}

    @staticmethod
    def checkpoint_config(
        request_id: UUID,
        snapshot_config: RunnableConfig,
    ) -> RunnableConfig:
        saved = snapshot_config.get("configurable", {})
        thread_id = str(request_id)

        if saved.get("thread_id") != thread_id:
            raise ValueError("Checkpoint belongs to a different workflow thread")

        checkpoint_id = saved.get("checkpoint_id")
        if not isinstance(checkpoint_id, str) or not checkpoint_id.strip():
            raise ValueError("Snapshot is missing its checkpoint ID")

        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": saved.get("checkpoint_ns", ""),
                "checkpoint_id": checkpoint_id,
            }
        }