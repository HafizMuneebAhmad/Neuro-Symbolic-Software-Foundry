import asyncio
import time
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langgraph.graph import START, END, StateGraph
from docker.errors import DockerException

from foundry_web import Checkpoints, create_app
from foundry.core.infrastructure_errors import InfrastructureUnavailable, is_infrastructure_error
from foundry.graph.state import FoundryState
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.graph.orchestrator_nodes import OrchestratorNodes
from foundry.graph.sandbox_execution_node import SandboxExecutionNode
from foundry.memory.checkpointer import open_checkpointer
from web_fixture import generate


def test_network_and_docker_recover_same_checkpoint_after_restart(tmp_path):
    calls = {'prepare': 0, 'model': 0, 'docker': 0}
    database = tmp_path / 'checkpoints.sqlite'

    def prepare(state):
        calls['prepare'] += 1
        return {'workflow_status': 'running', 'current_stage': 'coding'}

    async def model(state):
        calls['model'] += 1
        if calls['model'] == 1:
            raise InfrastructureUnavailable('Network unavailable')
        return await generate(state)

    def docker(state):
        calls['docker'] += 1
        if calls['docker'] == 1:
            raise InfrastructureUnavailable('Docker unavailable')
        return {}

    class Runner(FoundryWorkflowRunner):
        def __init__(self, saver):
            self._checkpointer = saver
            self._recursion_limit = 25
            graph = StateGraph(FoundryState)
            for name, node in [('initialization', prepare), ('coding', model), ('sandbox_execution', docker), ('human_review', OrchestratorNodes(None).checkpointed_human_review)]:
                graph.add_node(name, node)
            graph.add_edge(START, 'initialization')
            graph.add_edge('initialization', 'coding')
            graph.add_edge('coding', 'sandbox_execution')
            graph.add_edge('sandbox_execution', 'human_review')
            graph.add_edge('human_review', END)
            self.graph = graph.compile(checkpointer=saver)

    @asynccontextmanager
    async def runner():
        async with open_checkpointer(database) as saver:
            yield Runner(saver)

    def app():
        return create_app(checkpoint=Checkpoints(database), ledger_path=tmp_path / 'web.sqlite', runner_factory=runner)

    identity = str(uuid4())
    def settle(client):
        for _ in range(100):
            response = client.get('/api/runs/' + identity)
            assert response.status_code == 200
            data = response.json()
            if not data['executing']:
                return data
            time.sleep(.03)
        raise AssertionError('Run did not settle')

    with TestClient(app()) as client:
        assert client.post('/api/runs', json={'request_id':identity, 'description':'Implement integer increment function.', 'acceptance_criteria':['Return input plus one.']}).status_code == 202
        data = settle(client)
        assert data['status'] == 'paused' and data['workflow_status'] == 'running'
        assert data['can_resume'] and data['request_id'] == identity
        assert calls == {'prepare':1, 'model':1, 'docker':0}
    with TestClient(app()) as client:
        assert settle(client)['status'] == 'paused'
        assert calls['model'] == 1  # Opening a URL never resumes.
        assert client.post('/api/runs/'+identity+'/resume').status_code == 202
        assert client.post('/api/runs/'+identity+'/resume').status_code == 409
        data = settle(client)
        assert data['status'] == 'paused' and data['files']['counter.py']
        assert calls == {'prepare':1, 'model':2, 'docker':1}
    with TestClient(app()) as client:
        assert client.post('/api/runs/'+identity+'/resume').status_code == 202
        data = settle(client)
        assert data['review_pending'] and not data['can_resume']
        assert calls == {'prepare':1, 'model':2, 'docker':2}
        assert client.post('/api/runs/'+identity+'/resume').status_code == 409
        assert client.post('/api/runs/'+identity+'/review', json={'approved':False}).status_code == 202
        assert settle(client)['status'] == 'failed'


def test_docker_exception_escapes_sandbox_failure(monkeypatch):
    from unittest.mock import Mock
    from foundry.agents.code_artifact_collector import CodeArtifactCollector
    monkeypatch.setattr(CodeArtifactCollector, 'collect', lambda state: [Mock()])
    # Exercise a daemon failure before report synchronization.
    from foundry.schemas.sandbox_execution import SandboxExecutionRequest
    monkeypatch.setattr('foundry.graph.sandbox_execution_node.SandboxExecutionRequest', lambda **kwargs: Mock())
    service = Mock()
    service.run.side_effect = DockerException('daemon offline')
    with pytest.raises(InfrastructureUnavailable):
        asyncio.run(SandboxExecutionNode(service).run({'current_stage':'human_review', 'workflow_status':'waiting_for_approval'}))


@pytest.mark.parametrize('error', [TimeoutError(), ConnectionError(), DockerException(), InfrastructureUnavailable()])
def test_infrastructure_classification(error):
    assert is_infrastructure_error(error)


def test_validation_is_not_an_outage():
    assert not is_infrastructure_error(ValueError('Invalid generated code'))


def test_outage_before_first_checkpoint_retains_submission_identity(tmp_path):
    from web_fixture import DeterministicRunner
    database = tmp_path / 'checkpoints.sqlite'
    attempts = []

    @asynccontextmanager
    async def runner():
        attempts.append(True)
        if len(attempts) == 1:
            raise ConnectionError('Service unavailable before runner creation')
        async with open_checkpointer(database) as saver:
            yield DeterministicRunner(saver)

    def app():
        return create_app(checkpoint=Checkpoints(database), ledger_path=tmp_path / 'web.sqlite', runner_factory=runner)

    identity = str(uuid4())
    def settle(client):
        for _ in range(100):
            result = client.get('/api/runs/'+identity).json()
            if not result['executing']:
                return result
            time.sleep(.03)
        raise AssertionError('Run did not settle')

    with TestClient(app()) as client:
        client.post('/api/runs', json={'request_id':identity, 'description':'Implement an increment function.', 'acceptance_criteria':['Return input plus one.']})
        assert settle(client)['status'] == 'paused'
        assert not database.exists()
    with TestClient(app()) as client:
        assert settle(client)['can_resume']
        assert len(attempts) == 1
        assert client.post('/api/runs/'+identity+'/resume').status_code == 202
        result = settle(client)
        assert result['request_id'] == identity and result['review_pending']
