"""Browser adapter. Workflow decisions remain in FoundryWorkflowRunner."""
import asyncio
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from foundry_live import load_environment, local_path, open_runner, required
from foundry.memory.checkpointer import open_checkpointer
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity


def safe_text(value):
    text = str(value)
    for key, secret in os.environ.items():
        if any(word in key.upper() for word in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD')) and len(secret) >= 4:
            text = text.replace(secret, '[redacted]')
    text = re.sub(r'-----BEGIN[^\n]*PRIVATE KEY-----.*?-----END[^\n]*PRIVATE KEY-----', '[redacted]', text, flags=re.S)
    text = re.sub(r'(?i)(bearer\s+|(?:api[_-]?key|token|password|secret)[\s"\x27:=]+)[^\s,"\x27]+', r'\1[redacted]', text)
    return text


async def read_request(request_id):
    load_environment()
    path = local_path('FOUNDRY_MEMORY_ROOT') / UUID(required('FOUNDRY_PROJECT_ID')).hex / 'checkpoints.sqlite'
    async with open_checkpointer(path) as saver:
        saved = await saver.aget_tuple(WorkflowCheckpointIdentity.thread_config(request_id))
    if saved is None:
        raise LookupError('No saved request with this ID.')
    values = saved.checkpoint['channel_values']
    requirement = values.get('requirement')
    if requirement is None or requirement.request_id != request_id:
        raise ValueError('Checkpoint request identity mismatch.')
    return values


class BrowserRunner:
    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=4)
        self._lock = threading.Lock()
        self._jobs = {}
        self._errors = {}

    def busy(self, request_id):
        with self._lock:
            job = self._jobs.get(request_id)
            return job is not None and not job.done()

    def error(self, request_id):
        with self._lock:
            return self._errors.get(request_id)

    def start(self, request_id, *, requirement=None, approved=None):
        with self._lock:
            previous = self._jobs.get(request_id)
            if previous is not None and (not previous.done() or requirement is not None):
                return False
            self._errors.pop(request_id, None)
            self._jobs[request_id] = self._pool.submit(self._execute, request_id, requirement, approved)
            return True

    def _execute(self, request_id, requirement, approved):
        async def execute():
            load_environment()
            async with open_runner() as runner:
                if requirement is not None:
                    await runner.run(requirement)
                else:
                    await runner.submit_review(request_id, approved=approved)
        try:
            asyncio.run(execute())
        except Exception as exc:
            with self._lock:
                self._errors[request_id] = safe_text(exc)

    def read(self, request_id):
        return asyncio.run(read_request(request_id))
