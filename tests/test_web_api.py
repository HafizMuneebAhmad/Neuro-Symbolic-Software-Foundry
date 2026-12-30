import time
from uuid import uuid4
from fastapi.testclient import TestClient

from foundry_web import Checkpoints, create_app
from web_fixture import DeterministicRunner
from foundry.memory.checkpointer import open_checkpointer
from contextlib import asynccontextmanager


def test_persisted_submission_and_review(tmp_path):
    database = tmp_path / 'checkpoints.sqlite'
    @asynccontextmanager
    async def runner():
        async with open_checkpointer(database) as saver:
            yield DeterministicRunner(saver)
    def new_app():
        return create_app(checkpoint=Checkpoints(database), ledger_path=tmp_path / 'web.sqlite', runner_factory=runner)
    def wait(client, identity):
        for _ in range(100):
            response = client.get('/api/runs/' + identity)
            assert response.status_code == 200
            data = response.json()
            if not data['executing']:
                return data
            time.sleep(.03)
        raise AssertionError('Workflow did not settle')
    with TestClient(new_app()) as client:
        assert client.post('/api/runs', json={'description':'short','acceptance_criteria':[]}).status_code == 422
        assert client.get('/api/runs/' + str(uuid4())).status_code == 404
        identities = []
        for approved in (True, False):
            identity = str(uuid4())
            identities.append(identity)
            payload = {'request_id':identity,'description':'Implement an integer increment function.','acceptance_criteria':['Return input plus one.']}
            assert client.post('/api/runs',json=payload).status_code == 202
            assert client.post('/api/runs',json=payload).status_code == 202
            state = wait(client,identity)
            assert state['review_pending']
            assert 'counter.py' in state['files']
            assert client.post(f'/api/runs/{identity}/review',json={'approved':approved}).status_code == 202
            state = wait(client,identity)
            assert state['status'] == ('completed' if approved else 'failed')
            assert client.post(f'/api/runs/{identity}/review',json={'approved':approved}).status_code == 409
        identity = str(uuid4())
        client.post('/api/runs',json={'request_id':identity,'description':'FAIL generation of increment function.','acceptance_criteria':['Return sum.']})
        failed = wait(client,identity)
        assert failed['stage'] == 'architecture' and failed['status'] == 'failed'
        assert 'fixture-private-value' not in str(failed)
    with TestClient(new_app()) as client:
        assert client.get('/api/runs/'+identities[0]).json()['status'] == 'completed'
