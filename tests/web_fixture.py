"""Deterministic API server for browser tests. Uses real runner and SQLite checkpoints."""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from foundry_web import Checkpoints, create_app
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.state import FoundryState
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.memory.checkpointer import open_checkpointer
from foundry.schemas.agent_task import AgentTask
from foundry.schemas.agent_result import AgentResult
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.code_artifact import ModuleCodeArtifact
from langgraph.graph import START, END, StateGraph

ROOT = Path(os.environ.get('FOUNDRY_WEB_TEST_ROOT', '.tools/web-test'))
DATABASE = ROOT / 'checkpoints.sqlite'
calls = {'run': 0, 'review': 0}
outages = set()


async def generate(state):
    await asyncio.sleep(0.15)
    if state['requirement'].description.startswith('PAUSE') and state['requirement'].request_id not in outages:
        from foundry.core.infrastructure_errors import InfrastructureUnavailable
        outages.add(state['requirement'].request_id)
        raise InfrastructureUnavailable('Simulated provider outage')
    if 'FAIL' in state['requirement'].description:
        return {'current_stage': 'architecture', 'workflow_status': 'failed', 'errors': ['Provider api_key=fixture-private-value failed']}
    task = AgentTask(assigned_to='coder', description='Implement increment function', input_data={'module_name': 'counter'}, status='completed')
    artifact = ModuleCodeArtifact(task_id=task.task_id, module_name='counter', files=[{'file_path': 'counter.py', 'content': 'def increment(x: int) -> int:\n    return x + 1\n'}])
    result = AgentResult(task_id=task.task_id, agent='coder', status='success', output_data={'code_artifact': artifact.model_dump(mode='json')}, execution_time_ms=1)
    architecture = ArchitectureSchema(project_name='counter', project_description=state['requirement'].description, modules=[{'name': 'counter', 'purpose': 'Provide integer increment operation.', 'files': ['counter.py'], 'public_interfaces': ['increment']}], entrypoints=['counter'])
    return {'architecture': architecture, 'tasks': {str(task.task_id): task}, 'agent_results': {str(result.result_id): result}, 'current_stage': 'human_review', 'workflow_status': 'waiting_for_approval'}


class DeterministicRunner(FoundryWorkflowRunner):
    def __init__(self, saver):
        self._checkpointer = saver
        self._recursion_limit = 25
        graph = StateGraph(FoundryState)
        graph.add_node('sandbox_execution', generate)
        graph.add_node('human_review', OrchestratorNodes(None).checkpointed_human_review)
        graph.add_edge(START, 'sandbox_execution')
        graph.add_conditional_edges('sandbox_execution', lambda s: 'failed' if s['workflow_status'] == 'failed' else 'review', {'failed': END, 'review': 'human_review'})
        graph.add_edge('human_review', END)
        self.graph = graph.compile(checkpointer=saver)

    async def run(self, requirement):
        calls['run'] += 1
        return await super().run(requirement)

    async def submit_review(self, identity, *, approved):
        calls['review'] += 1
        return await super().submit_review(identity, approved=approved)


@asynccontextmanager
async def runner():
    async with open_checkpointer(DATABASE) as saver:
        yield DeterministicRunner(saver)


app = create_app(checkpoint=Checkpoints(DATABASE), ledger_path=ROOT / 'submissions.sqlite', runner_factory=runner)


@app.get('/api/test/stats')
async def stats():
    return calls
