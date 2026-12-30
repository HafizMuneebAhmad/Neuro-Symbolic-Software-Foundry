from contextlib import asynccontextmanager
from unittest.mock import patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

import foundry_ui_backend as adapter


class FakeBackend:
    def __init__(self):
        self.calls = []
        self.states = {}

    def busy(self, identity):
        return False

    def error(self, identity):
        return None

    def read(self, identity):
        return self.states[identity]

    def start(self, identity, **kwargs):
        self.calls.append((identity, kwargs))
        if 'requirement' in kwargs:
            self.states[identity] = dict(current_stage='human_review', workflow_status='waiting_for_approval', human_approved=None)
        else:
            self.states[identity].update(workflow_status='completed' if kwargs['approved'] else 'failed', human_approved=kwargs['approved'])


def test_submission_rerun_reopen_and_review():
    fake = FakeBackend()
    with patch.object(adapter, 'BrowserRunner', return_value=fake):
        app = AppTest.from_file('../streamlit_app.py').run()
        app.button(key='run').click().run()
        assert app.error and not fake.calls
        app.text_area(key='description').set_value('Build a Python addition function')
        app.text_area(key='criteria').set_value('Returns the sum')
        app.button(key='run').click().run()
        identity = fake.calls[0][0]
        assert str(identity) == app.session_state.request_id
        app.run()
        app.button(key='run').click().run()
        assert len(fake.calls) == 1
        app.text_input(key='saved_id').set_value(str(identity))
        app.button[0].click().run()
        assert app.session_state.request_id == str(identity)
        app.button(key=f'Reject_{identity}').click().run()
        assert fake.calls[-1] == (identity, {'approved': False})
        assert app.button(key=f'Approve_{identity}').disabled
        assert not app.exception


def test_adapter_review_uses_requested_identity():
    calls = []
    class Runner:
        async def submit_review(self, identity, *, approved):
            calls.append((identity, approved))
    @asynccontextmanager
    async def runner():
        yield Runner()
    identity = uuid4()
    with patch.object(adapter, 'open_runner', runner):
        backend = adapter.BrowserRunner()
        backend._execute(identity, None, True)
        assert calls == [(identity, True)]
        assert backend.error(identity) is None
        backend._pool.shutdown()
