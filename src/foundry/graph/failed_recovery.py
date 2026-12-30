"""Find retry checkpoints on the current branch without mutating saved history."""
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity

STAGES = ('architecture', 'formal_specification', 'coding', 'verification', 'security_audit', 'sandbox_execution')


async def recovery_points(graph, request_id):
    snapshot = await graph.aget_state(WorkflowCheckpointIdentity.thread_config(request_id))
    if snapshot.values.get('workflow_status') != 'failed' or snapshot.values.get('human_approved') is False:
        return {}
    points = {}
    for _ in range(1000):
        if len(snapshot.next) == 1 and snapshot.next[0] in STAGES and not snapshot.interrupts and snapshot.values.get('workflow_status') != 'failed':
            WorkflowCheckpointIdentity.checkpoint_config(request_id, snapshot.config)
            points.setdefault(snapshot.next[0], snapshot.config)
        if not snapshot.parent_config:
            break
        snapshot = await graph.aget_state(snapshot.parent_config)
    return {stage: points[stage] for stage in STAGES if stage in points}
