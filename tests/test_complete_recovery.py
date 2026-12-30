"""Full graph, real agents, deterministic model responses, optional real Docker."""
import asyncio
import os
from contextlib import closing
from unittest.mock import AsyncMock, Mock

import pytest

from foundry_live import load_environment, required
from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.verifier_agent import VerifierAgent
from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.agents.registry import AgentRegistry
from foundry.core.config import OrchestratorConfig, ExecutionPolicy
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.sandbox_config import SandboxConfig
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.memory.checkpointer import open_checkpointer
from foundry.sandbox.execution_service import SandboxExecutionService
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification_draft import FormalSpecificationDraft
from foundry.schemas.code_artifact import ModuleCodeDraft
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.sandbox_execution import SandboxExecutionReport, SandboxExecutionResult


def model(*responses):
    result = Mock()
    result.with_structured_output.return_value.ainvoke = AsyncMock(side_effect=list(responses))
    return result


def make_runner(saver, sandbox, *, fail_verification_once=False):
    architecture = ArchitectureSchema(project_name='integer_adder', project_description='Add two integer values and return their exact sum.', modules=[{'name':'adder','purpose':'Implement integer addition and its unit tests.','files':['adder.py','tests/test_adder.py'],'public_interfaces':['add_numbers(a: int, b: int) -> int']}], entrypoints=['adder'])
    specification = FormalSpecificationDraft.model_validate({'constraints':[{'constraint_id':'post_sum','constraint_type':'postcondition','description':'Return the sum of the inputs.','expression':'(= result (+ a b))','variables':['result','a','b']}]})
    good_test = 'from adder import add_numbers\n\n\ndef test_addition() -> None:\n    assert add_numbers(2, 3) == 5\n'
    def draft(test):
        return ModuleCodeDraft(files=[{'file_path':'adder.py','content':'def add_numbers(a: int, b: int) -> int:\n    return a + b\n'}, {'file_path':'tests/test_adder.py','content':test}])
    architect_model = model(architecture)
    spec_model = model(specification)
    coder_model = model(draft('import pytest\n\n'+good_test), draft(good_test))
    registry = AgentRegistry()
    verifier = VerifierAgent()
    if fail_verification_once:
        original_execute = verifier.execute
        attempts = []
        async def execute(task):
            attempts.append(True)
            if len(attempts) == 1:
                raise ValueError('Simulated verifier defect')
            return await original_execute(task)
        verifier.execute = execute
    for agent in (ArchitectAgent(architect_model), FormalSpecifierAgent(spec_model), CoderAgent(coder_model), verifier, SecurityAuditorAgent()):
        registry.register(agent)
    orchestrator = FoundryOrchestrator(registry, OrchestratorConfig(default_policy=ExecutionPolicy(max_retries=0)))
    runner = FoundryWorkflowRunner(orchestrator, sandbox, checkpointer=saver)
    runner._fixture_orchestrator = orchestrator
    return runner, (architect_model, spec_model, coder_model)


class DeterministicSandbox:
    def run(self, request, **kwargs):
        files = {file.file_path:file.content for artifact in request.artifacts for file in artifact.files}
        bad = 'import pytest' in files['tests/test_adder.py']
        checks = {name:SandboxExecutionResult(task_id=request.task_id, status='failed' if name=='ruff' and bad else 'passed', exit_code=1 if name=='ruff' and bad else 0, stdout='F401 unused pytest import\n --> tests/test_adder.py:1:8' if name=='ruff' and bad else '', duration_seconds=.1) for name in ('compile','ruff','mypy','pytest')}
        return SandboxExecutionReport(task_id=request.task_id, checks=checks)


@pytest.mark.parametrize('real_docker', [False, True])
def test_full_workflow_repairs_lint_and_completes_after_explicit_review(tmp_path, real_docker):
    if real_docker and os.environ.get('FOUNDRY_RUN_DOCKER_E2E') != '1':
        pytest.skip('Enable real Docker integration explicitly')
    async def exercise(sandbox):
        async with open_checkpointer(tmp_path/'complete.sqlite') as saver:
            runner, models = make_runner(saver, sandbox)
            requirement = RequirementInput(description='Implement a function to add two integers.', acceptance_criteria=['Return the exact sum of both inputs.'])
            waiting = await runner.run(requirement)
            assert waiting['workflow_status'] == 'waiting_for_approval', waiting.get('errors')
            assert waiting['human_approved'] is None
            assert len(waiting['sandbox_reports']) == 2
            assert {report.status for report in waiting['sandbox_reports'].values()} == {'passed','failed'}
            assert 'import pytest' not in CodeArtifactCollector.build(waiting)['tests/test_adder.py']
            assert [m.with_structured_output.return_value.ainvoke.await_count for m in models] == [1,1,2]
            final = await runner.submit_review(requirement.request_id, approved=True)
            assert final['workflow_status'] == 'completed'
            assert final['requirement'].request_id == requirement.request_id
            assert final['human_approved'] is True
    if real_docker:
        import docker
        load_environment()
        with closing(docker.from_env()) as client:
            asyncio.run(exercise(SandboxExecutionService(client, SandboxConfig(image=required('FOUNDRY_RUNNER_IMAGE')))))
    else:
        asyncio.run(exercise(DeterministicSandbox()))


def test_retry_failed_verifier_preserves_earlier_stages(tmp_path):
    from foundry.graph.failed_recovery import recovery_points
    async def exercise():
        async with open_checkpointer(tmp_path/'retry.sqlite') as saver:
            runner, models = make_runner(saver, DeterministicSandbox(), fail_verification_once=True)
            requirement = RequirementInput(description='Implement exact integer addition.', acceptance_criteria=['Return the input sum.'])
            failed = await runner.run(requirement)
            assert failed['workflow_status'] == 'failed'
            assert failed['current_stage'] == 'verification'
            points = await recovery_points(runner.graph, requirement.request_id)
            assert 'verification' in points and 'architecture' in points
            waiting = await runner.retry_failed(requirement.request_id, stage='verification')
            assert waiting['workflow_status'] == 'waiting_for_approval', waiting.get('errors')
            assert waiting['architecture'] == failed['architecture']
            assert waiting['formal_specification'] == failed['formal_specification']
            assert waiting['requirement'].request_id == requirement.request_id
            assert [m.with_structured_output.return_value.ainvoke.await_count for m in models] == [1,1,2]
            final = await runner.submit_review(requirement.request_id, approved=True)
            assert final['workflow_status'] == 'completed'
            with pytest.raises(ValueError):
                await runner.retry_failed(requirement.request_id, stage='verification')
    asyncio.run(exercise())
