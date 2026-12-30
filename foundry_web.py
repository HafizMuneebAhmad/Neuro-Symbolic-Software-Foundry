"""Local FastAPI adapter. Run one uvicorn worker so job ownership stays local."""
import asyncio
import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StrictBool

from foundry_live import load_environment, local_path, open_runner, required
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.dependency_context_resolver import DependencyContextResolver
from foundry.graph.workflow import WorkflowStage
from foundry.graph.workflow_graph import FoundryWorkflowGraph
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity
from foundry.memory.checkpointer import open_checkpointer
from foundry.schemas.requirements import RequirementInput
from foundry.core.infrastructure_errors import is_infrastructure_error


def redact(value):
    text = str(value)
    for key, secret in os.environ.items():
        if any(part in key.upper() for part in ('KEY', 'SECRET', 'TOKEN', 'PASSWORD')) and len(secret) > 3:
            text = text.replace(secret, '[redacted]')
    text = re.sub(r'-----BEGIN[^\n]*PRIVATE KEY-----.*?-----END[^\n]*PRIVATE KEY-----', '[redacted]', text, flags=re.S)
    return re.sub(r'(?i)(bearer\s+|(?:api[_-]?key|token|password|secret)[\s"\x27:=]+)[^\s,"\x27]+', r'\1[redacted]', text)


def clean(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {redact(key): ('[redacted]' if re.search(r'(?i)^(api_key|private_key|password|secret|access_token)$', str(key)) else clean(item)) for key, item in value.items()}
    return value


def failure_diagnostics(state):
    """Classify stored failures without returning raw provider exception text."""
    messages = list(state.get('errors', []))
    messages.extend(result.error_message for result in state.get('agent_results', {}).values() if result.error_message)
    diagnostics = []
    for message in messages:
        if 'Only integer annotations are supported' in message:
            diagnostics.append('Architecture declares non-integer types, but this verifier supports integer functions (QF_LIA). Retry Architecture to regenerate a compatible contract, or revise an explicit float requirement. Existing files have not been changed.')
        elif 'Unsupported statement: Raise' in message:
            diagnostics.append('Verification encountered an input-validation exception branch. Support has been added for guards proven unreachable under the formal preconditions. This saved failure is unchanged.')
        elif 'Unsupported reachable exception' in message:
            diagnostics.append('Generated code can raise an exception for inputs allowed by its formal preconditions, or uses an unsupported exception guard. Inspect the requirement, specification, and code.')
        elif 'Unsupported expression: Call' in message:
            diagnostics.append('Verification could not interpret a function call in the generated code. Integer abs() support has been added for future verification. This saved failure is unchanged.')
        elif '503' in message or 'UNAVAILABLE' in message:
            diagnostics.append('The model provider was temporarily unavailable (503). This request was not retried by the web app.')
        elif "expected AST, got 'NoneType'" in message:
            diagnostics.append('Python interface validation failed on a missing return annotation. The validator has been fixed for future runs. This saved failure is unchanged.')
    return list(dict.fromkeys(diagnostics)) or (['The backend recorded a failure at this stage. Inspect available reports and local backend diagnostics.'] if messages else [])


class Checkpoints:
    def __init__(self, path):
        self.path = Path(path)

    async def can_resume(self, identity):
        if not self.path.is_file():
            return False
        async with open_checkpointer(self.path) as saver:
            graph = FoundryWorkflowGraph(None, None).build(checkpointer=saver)
            snapshot = await graph.aget_state(WorkflowCheckpointIdentity.thread_config(identity))
        return bool(snapshot.next) and not snapshot.interrupts and snapshot.values.get('workflow_status') not in ('failed', 'completed')

    async def retry_stages(self, identity):
        if not self.path.is_file():
            return []
        from foundry.graph.failed_recovery import recovery_points
        async with open_checkpointer(self.path) as saver:
            graph = FoundryWorkflowGraph(None, None).build(checkpointer=saver)
            return list(await recovery_points(graph, identity))

    async def read(self, identity):
        if not self.path.is_file():
            return None
        async with open_checkpointer(self.path) as saver:
            graph = FoundryWorkflowGraph(None, None).build(checkpointer=saver)
            snapshot = await graph.aget_state(WorkflowCheckpointIdentity.thread_config(identity))
        if not snapshot.values or 'requirement' not in snapshot.values:
            return None
        WorkflowCheckpointIdentity.checkpoint_config(identity, snapshot.config)
        if snapshot.values['requirement'].request_id != identity:
            raise ValueError('Checkpoint identity mismatch')
        pending = snapshot.next == ('human_review',) and len(snapshot.interrupts) == 1 and snapshot.interrupts[0].value == {'kind': 'human_review', 'request_id': str(identity)}
        return snapshot.values, pending


class Ledger:
    def __init__(self, path):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS submissions (id TEXT PRIMARY KEY, payload TEXT NOT NULL, error TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS run_activity (id TEXT PRIMARY KEY, phase TEXT NOT NULL)')

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def get(self, identity):
        with self.connect() as db:
            return db.execute('SELECT payload,error FROM submissions WHERE id=?', (str(identity),)).fetchone()

    def claim(self, requirement):
        payload = requirement.model_dump_json()
        with self.connect() as db:
            existing = db.execute('SELECT payload FROM submissions WHERE id=?', (str(requirement.request_id),)).fetchone()
            if existing:
                if existing[0] != payload:
                    raise HTTPException(409, 'This request ID already belongs to another submission.')
                return False
            db.execute('INSERT INTO submissions VALUES (?,?,NULL)', (str(requirement.request_id), payload))
            return True

    def phase(self, identity):
        with self.connect() as db:
            row = db.execute('SELECT phase FROM run_activity WHERE id=?', (str(identity),)).fetchone()
            return row[0] if row else None

    def error(self, identity, message, phase='stopped'):
        with self.connect() as db:
            db.execute('UPDATE submissions SET error=? WHERE id=?', (message, str(identity)))
            db.execute('INSERT OR REPLACE INTO run_activity VALUES (?,?)', (str(identity), phase))


class Review(BaseModel):
    approved: StrictBool


class RetryStage(BaseModel):
    stage: str


def create_app(*, checkpoint=None, ledger_path=None, runner_factory=open_runner):
    jobs = {}
    locks = {}

    @asynccontextmanager
    async def lifespan(app):
        load_environment()
        if checkpoint is None:
            root = local_path('FOUNDRY_MEMORY_ROOT') / UUID(required('FOUNDRY_PROJECT_ID')).hex
            app.state.checkpoints = Checkpoints(root / 'checkpoints.sqlite')
            app.state.ledger = Ledger(root / 'web-submissions.sqlite')
        else:
            app.state.checkpoints = checkpoint
            app.state.ledger = Ledger(ledger_path)
        yield
        if jobs:
            await asyncio.gather(*list(jobs.values()), return_exceptions=True)

    app = FastAPI(title='Foundry local API', lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Omit input and validator context, which may contain submitted secrets.
        return JSONResponse(status_code=422, content={'detail': [{'loc': list(e['loc']), 'msg': e['msg'], 'type': e['type']} for e in exc.errors()]})

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        return JSONResponse(status_code=503, content={'detail': 'Foundry storage is unavailable. Check the local backend configuration.'})

    async def work(identity, requirement=None, approved=None, resume=False, retry_stage=None):
        app.state.ledger.error(identity, None, 'active')
        def execute():
            async def run():
                async with runner_factory() as runner:
                    if retry_stage is not None:
                        await runner.retry_failed(identity, stage=retry_stage)
                    elif resume:
                        await runner.resume(identity)
                    elif requirement is not None:
                        await runner.run(requirement)
                    else:
                        await runner.submit_review(identity, approved=approved)
            asyncio.run(run())
        try:
            await asyncio.to_thread(execute)
            app.state.ledger.error(identity, None, 'idle')
        except Exception as exc:
            if is_infrastructure_error(exc):
                app.state.ledger.error(identity, 'Infrastructure unavailable. Restore the API/network or Docker service, then choose Resume run. Saved progress and request identity are preserved.', 'paused')
            else:
                app.state.ledger.error(identity, 'Execution stopped. Inspect saved outputs and local configuration. No workflow was automatically resumed.')

    def active(identity):
        return identity in jobs and not jobs[identity].done()

    @app.post('/api/runs', status_code=202)
    async def submit(requirement: RequirementInput):
        identity = requirement.request_id
        async with locks.setdefault(identity, asyncio.Lock()):
            if await app.state.checkpoints.read(identity) is not None:
                if not app.state.ledger.get(identity):
                    raise HTTPException(409, 'A checkpoint already exists for this request ID.')
            if app.state.ledger.claim(requirement):
                jobs[identity] = asyncio.create_task(work(identity, requirement=requirement))
        return {'request_id': str(identity)}

    @app.get('/api/runs/{identity}')
    async def read(identity: UUID):
        executing_before_read = active(identity)
        saved = await app.state.checkpoints.read(identity)
        entry = app.state.ledger.get(identity)
        if saved is None and entry is None:
            raise HTTPException(404, 'No checkpoint or submission exists for this request ID. Confirm the ID and the configured project storage.')
        running = executing_before_read or active(identity)
        state, pending = saved if saved else ({'requirement': RequirementInput.model_validate_json(entry[0])}, False)
        files = {}
        artifact_note = None
        try:
            files = CodeArtifactCollector.build(state)
        except (ValueError, KeyError):
            # Preserve completed modules if another module failed. Resolve the same repair lineage.
            artifacts = []
            architecture = state.get('architecture')
            for module in architecture.modules if architecture else []:
                try:
                    artifacts.append(DependencyContextResolver.resolve_artifact(state, module.name))
                except (ValueError, KeyError):
                    pass
            if artifacts:
                try:
                    files = CodeArtifactCollector.assemble(artifacts)
                    artifact_note = 'Partial output. Some modules are unavailable.'
                except ValueError:
                    artifact_note = 'Generated files could not be assembled safely.'
        status = state.get('workflow_status')
        recovery = None
        error = entry[1] if entry else None
        resumable = not running and not pending and status not in ('failed', 'completed') and (
            await app.state.checkpoints.can_resume(identity)
            or (saved is None and entry is not None and app.state.ledger.phase(identity) in ('paused', 'active'))
        )
        if not running and status not in ('completed', 'failed') and not pending:
            recovery = error or 'This API process is not executing the request. Its checkpoint may be interrupted or unavailable after restart. Opening this page does not resume execution. Use the existing backend recovery workflow.'
        records = {key: state.get(key) for key in ('architecture', 'formal_specification', 'verification_reports', 'sandbox_reports')}
        records['security_reports'] = {key: result.output_data for key, result in state.get('agent_results', {}).items() if result.agent == 'security_auditor'}
        evidence = set()
        if state.get('current_stage') not in (None, 'initialization') and status != 'initialized':
            evidence.add('initialization')
        for role, stage in {'architect': 'architecture', 'formal_specifier': 'formal_specification', 'coder': 'coding', 'verifier': 'verification', 'security_auditor': 'security_audit'}.items():
            tasks = [task for task in state.get('tasks', {}).values() if task.assigned_to == role]
            if tasks and all(task.status == 'completed' for task in tasks):
                evidence.add(stage)
        if status == 'completed':
            evidence.add('completed')
        result = {'request_id': str(identity), 'requirement': state['requirement'], 'stage': state.get('current_stage'), 'status': status, 'executing': running, 'review_pending': pending and status == 'waiting_for_approval' and not running, 'files': files, 'artifact_note': artifact_note, 'records': records, 'stage_evidence': sorted(evidence), 'stages': [stage.value for stage in WorkflowStage], 'recovery': recovery, 'error': error, 'errors': ['The backend recorded a failure at this stage. Inspect available reports and local backend diagnostics.'] if state.get('errors') else []}
        result['errors'] = failure_diagnostics(state)
        result['workflow_status'] = status
        result['can_resume'] = resumable
        result['retry_stages'] = await app.state.checkpoints.retry_stages(identity) if status == 'failed' and not running else []
        result['suggested_retry_stage'] = state.get('current_stage')
        if any(item.error_message and 'Only integer annotations' in item.error_message for item in state.get('agent_results', {}).values()):
            result['suggested_retry_stage'] = 'architecture'
        elif state.get('current_stage') == 'human_review':
            result['suggested_retry_stage'] = 'sandbox_execution' if state.get('sandbox_reports') else None
        if resumable:
            result['status'] = 'paused'
            result['recovery'] = error or 'Execution is interrupted. Resume run continues from the last saved checkpoint using this request ID.'
        return clean(jsonable_encoder(result))

    @app.post('/api/runs/{identity}/retry', status_code=202)
    async def retry_stage(identity: UUID, decision: RetryStage):
        async with locks.setdefault(identity, asyncio.Lock()):
            if active(identity):
                raise HTTPException(409, 'This request is already executing.')
            stages = await app.state.checkpoints.retry_stages(identity)
            if decision.stage not in stages:
                raise HTTPException(409, 'No eligible failed-stage checkpoint. Human rejection cannot be retried.')
            saved = await app.state.checkpoints.read(identity)
            app.state.ledger.claim(saved[0]['requirement'])
            jobs[identity] = asyncio.create_task(work(identity, retry_stage=decision.stage))
        return {'request_id': str(identity)}

    @app.post('/api/runs/{identity}/resume', status_code=202)
    async def resume_run(identity: UUID):
        async with locks.setdefault(identity, asyncio.Lock()):
            if active(identity):
                raise HTTPException(409, 'This request is already executing.')
            saved = await app.state.checkpoints.read(identity)
            entry = app.state.ledger.get(identity)
            if saved is None and entry is None:
                raise HTTPException(404, 'No saved request exists.')
            if await app.state.checkpoints.can_resume(identity):
                if entry is None:
                    app.state.ledger.claim(saved[0]['requirement'])
                jobs[identity] = asyncio.create_task(work(identity, resume=True))
            elif saved is None and entry is not None and app.state.ledger.phase(identity) in ('paused', 'active'):
                requirement = RequirementInput.model_validate_json(entry[0])
                jobs[identity] = asyncio.create_task(work(identity, requirement=requirement))
            else:
                raise HTTPException(409, 'This request has no interrupted execution to resume. Human review requires an explicit review decision.')
        return {'request_id': str(identity)}

    @app.post('/api/runs/{identity}/review', status_code=202)
    async def review(identity: UUID, decision: Review):
        async with locks.setdefault(identity, asyncio.Lock()):
            if active(identity):
                raise HTTPException(409, 'This request is already executing a workflow or review action.')
            saved = await app.state.checkpoints.read(identity)
            if saved is None:
                raise HTTPException(404, 'No checkpoint exists for this request.')
            state, pending = saved
            if not pending or state.get('workflow_status') != 'waiting_for_approval':
                raise HTTPException(409, 'This request is not waiting for human review.')
            app.state.ledger.claim(state['requirement'])
            jobs[identity] = asyncio.create_task(work(identity, approved=decision.approved))
        return {'request_id': str(identity)}

    return app


app = create_app()
