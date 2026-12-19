import json

from dataclasses import replace
from unittest.mock import Mock, AsyncMock

import pytest

from foundry.core.config import (
    OrchestratorConfig,
    ExecutionPolicy
)

from foundry.core.orchestrator import FoundryOrchestrator

from foundry.agents.registry import AgentRegistry
from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.verifier_agent import VerifierAgent

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.proof_obligation_builder import ProofObligationBuilder
from foundry.agents.proof_evidence import ProofCertificateBuilder

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofStatus
)

from foundry.agents.retrying_verification_engine import (
    RetryingVerificationEngine
)

from foundry.agents.property_testing_engine import (
    PropertyTestingEngine
)

from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus

from foundry.schemas.requirements import RequirementInput

from foundry.schemas.architecture import (
    ArchitectureSchema,
    ModuleSpec
)

from foundry.schemas.formal_specification import (
    FormalConstraint,
    ConstraintType
)

from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)

from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeDraft
)

from foundry.schemas.agent_task import (
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import AgentResultStatus

from foundry.schemas.verification_report import (
    VerificationStatus,
    SolverStatus
)

from foundry.schemas.verification_property import (
    VerificationPlan,
    VerificationProperty,
    VerificationTarget
)

from foundry.schemas.proof_evidence import ProofCertificate


VALID_SOURCE = (
    "def calculate(x: int) -> int:\n"
    "    return x + 1\n"
)


class PipelineHarness:

    @staticmethod
    def mock_model(*responses):

        structured_model = Mock()

        structured_model.ainvoke = AsyncMock(
            side_effect=list(responses)
        )

        model = Mock()

        model.with_structured_output.return_value = (
            structured_model
        )

        return model

    @staticmethod
    def make_constraints(
        precondition="(>= x 0)"
    ):

        return [
            FormalConstraint(
                constraint_id="PRE_001",
                description="Define valid input domain.",
                expression=precondition,
                constraint_type=ConstraintType.PRECONDITION,
                variables=["x"]
            ),
            FormalConstraint(
                constraint_id="POST_001",
                description="Result must be non-negative.",
                expression="(>= result 0)",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result"]
            ),
            FormalConstraint(
                constraint_id="POST_002",
                description="Result must equal input plus one.",
                expression="(= result (+ x 1))",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result", "x"]
            )
        ]

    @staticmethod
    def make_architecture():

        return ArchitectureSchema(
            project_name="calculator_project",
            project_description=(
                "A formally verified integer utility project."
            ),
            modules=[
                ModuleSpec(
                    name="calculator",
                    purpose="Perform integer calculations.",
                    files=["calculator.py"],
                    public_interfaces=["calculate"]
                )
            ],
            entrypoints=["calculator"]
        )

    def __init__(
        self,
        source=VALID_SOURCE,
        precondition="(>= x 0)",
        constraints=None,
        architecture=None,
        code_drafts=None,
        verifier=None
    ):

        self.requirement = RequirementInput(
            description=(
                "Implement a pure integer function "
                "satisfying formal mathematical constraints."
            ),
            acceptance_criteria=[
                "Implementation must satisfy all postconditions."
            ]
        )

        architecture = (
            architecture
            if architecture is not None
            else self.make_architecture()
        )

        constraints = (
            constraints
            if constraints is not None
            else self.make_constraints(precondition)
        )

        specification_draft = FormalSpecificationDraft(
            constraints=constraints
        )

        if code_drafts is None:

            code_drafts = [
                ModuleCodeDraft(
                    files=[
                        GeneratedFile(
                            file_path="calculator.py",
                            content=source
                        )
                    ]
                )
            ]

        self.architect_model = self.mock_model(
            architecture
        )

        self.formal_model = self.mock_model(
            specification_draft
        )

        self.coder_model = self.mock_model(
            *code_drafts
        )

        registry = AgentRegistry()

        registry.register(
            ArchitectAgent(self.architect_model)
        )

        registry.register(
            FormalSpecifierAgent(self.formal_model)
        )

        registry.register(
            CoderAgent(self.coder_model)
        )

        self.verifier = (
            verifier
            if verifier is not None
            else VerifierAgent(
                testing_engine=PropertyTestingEngine(
                    max_examples=50
                )
            )
        )

        registry.register(
            self.verifier
        )

        config = OrchestratorConfig(
            default_policy=ExecutionPolicy(
                max_retries=1,
                timeout_seconds=180,
                retry_delay_seconds=0
            )
        )

        self.orchestrator = FoundryOrchestrator(
            registry,
            config
        )

    async def run(self):

        state = self.orchestrator.initialize(
            self.requirement
        )

        stages = [
            (
                self.orchestrator.run_architecture,
                WorkflowStage.FORMAL_SPECIFICATION
            ),
            (
                self.orchestrator.run_formal_specification,
                WorkflowStage.CODING
            ),
            (
                self.orchestrator.run_coding,
                WorkflowStage.VERIFICATION
            ),
            (
                self.orchestrator.run_verification,
                WorkflowStage.SECURITY_AUDIT
            )
        ]

        for operation, expected_stage in stages:

            state = await operation(state)

            FoundryStateValidator.validate(state)

            if (
                state["workflow_status"]
                == WorkflowStatus.FAILED
            ):
                break

            assert state["current_stage"] == expected_stage

        return state

    @staticmethod
    def get_tasks(state, role):

        return [
            task
            for task in state["tasks"].values()
            if task.assigned_to == role
        ]

    @staticmethod
    def get_results(state, role):

        return [
            result
            for result in state["agent_results"].values()
            if result.agent == role
        ]

    @classmethod
    def get_verifier_result(cls, state):

        results = [
            result
            for result in cls.get_results(
                state,
                AgentRole.VERIFIER
            )
            if result.status == AgentResultStatus.SUCCESS
        ]

        assert len(results) == 1

        return results[0]

    @staticmethod
    def get_report(state):

        reports = list(
            state["verification_reports"].values()
        )

        assert len(reports) == 1

        return reports[0]

    @staticmethod
    def assert_verification_failed(state):

        assert (
            state["current_stage"]
            == WorkflowStage.VERIFICATION
        )

        assert (
            state["workflow_status"]
            == WorkflowStatus.FAILED
        )

        assert state["errors"]
pytestmark = pytest.mark.asyncio


async def test_complete_verified_pipeline():

    harness = PipelineHarness()

    state = await harness.run()

    assert (
        state["current_stage"]
        == WorkflowStage.SECURITY_AUDIT
    )

    assert (
        state["workflow_status"]
        == WorkflowStatus.RUNNING
    )

    assert state["architecture"] is not None
    assert state["formal_specification"] is not None
    assert state["errors"] == []

    assert len(state["tasks"]) == 4
    assert len(state["agent_results"]) == 4

    for task in state["tasks"].values():

        assert task.status == TaskStatus.COMPLETED

    for result in state["agent_results"].values():

        assert result.status == AgentResultStatus.SUCCESS

    report = harness.get_report(state)

    assert report.status == VerificationStatus.PROVEN
    assert report.solver_status == SolverStatus.UNSAT

    assert report.properties_checked == 2
    assert report.properties_passed == 2
    assert report.counterexamples == []
    assert report.proof_certificate is not None


async def test_complete_dependency_chain():

    harness = PipelineHarness()

    state = await harness.run()

    architect = harness.get_tasks(
        state,
        AgentRole.ARCHITECT
    )[0]

    formal = harness.get_tasks(
        state,
        AgentRole.FORMAL_SPECIFIER
    )[0]

    coder = harness.get_tasks(
        state,
        AgentRole.CODER
    )[0]

    verifier = harness.get_tasks(
        state,
        AgentRole.VERIFIER
    )[0]

    assert architect.dependencies == []

    assert formal.dependencies == [
        architect.task_id
    ]

    assert coder.dependencies == [
        formal.task_id
    ]

    assert set(verifier.dependencies) == {
        formal.task_id,
        coder.task_id
    }

    report = harness.get_report(state)

    assert report.task_id == verifier.task_id


async def test_generated_artifact_preservation():

    harness = PipelineHarness()

    state = await harness.run()

    project_files = CodeArtifactCollector.build(
        state
    )

    assert project_files == {
        "calculator.py": VALID_SOURCE
    }


async def test_replay_all_proof_certificates():

    harness = PipelineHarness()

    state = await harness.run()

    report = harness.get_report(state)

    result = harness.get_verifier_result(state)

    plan = VerificationPlan.model_validate(
        result.output_data["verification_plan"]
    )

    artifacts = CodeArtifactCollector.collect(
        state
    )

    obligations = ProofObligationBuilder().build(
        state["formal_specification"],
        plan,
        artifacts
    )

    certificates = [
        ProofCertificate.model_validate(item)
        for item in json.loads(
            report.proof_certificate
        )
    ]

    assert len(certificates) == len(obligations)

    certificate_builder = ProofCertificateBuilder(
        RetryingVerificationEngine()
    )

    for obligation, certificate in zip(
        obligations,
        certificates
    ):

        assert (
            certificate.property_id
            == obligation.property_id
        )

        assert certificate_builder.verify(
            certificate,
            obligation
        )


async def test_property_level_evidence():

    harness = PipelineHarness()

    state = await harness.run()

    result = harness.get_verifier_result(
        state
    )

    outcomes = result.output_data[
        "property_results"
    ]

    assert len(outcomes) == 2

    for outcome in outcomes:

        assert outcome["proof_status"] == "proven"

        assert (
            outcome["testing_status"]
            == "no_counterexample"
        )

        assert outcome["passed"] is True
        assert outcome["certificate"] is not None
        assert outcome["counterexample"] is None

        assert outcome["solver_attempts"] >= 1
        assert outcome["valid_examples"] > 0

        assert (
            outcome["tested_examples"]
            >= outcome["valid_examples"]
        )


async def test_counterexample_pipeline():

    harness = PipelineHarness(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    report = harness.get_report(state)

    assert (
        report.status
        == VerificationStatus.COUNTEREXAMPLE_FOUND
    )

    assert report.solver_status == SolverStatus.SAT

    assert report.properties_checked == 2
    assert report.properties_passed == 0

    assert len(report.counterexamples) == 2
    assert report.proof_certificate is None

    evidence = next(
        item
        for item in report.counterexamples
        if item["constraint_id"] == "POST_001"
    )

    assert evidence["inputs"] == {"x": 0}
    assert evidence["actual_result"] == -1


async def test_partial_property_success():

    harness = PipelineHarness(
        source=(
            "def calculate(x):\n"
            "    return x\n"
        )
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    report = harness.get_report(state)

    assert (
        report.status
        == VerificationStatus.COUNTEREXAMPLE_FOUND
    )

    assert report.properties_checked == 2
    assert report.properties_passed == 1

    assert len(report.counterexamples) == 1

    assert (
        report.counterexamples[0]["constraint_id"]
        == "POST_002"
    )

    assert report.proof_certificate is None


async def test_no_valid_concrete_samples():

    harness = PipelineHarness(
        precondition="(> x 10000)"
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    report = harness.get_report(state)

    assert report.status == VerificationStatus.UNKNOWN

    assert report.properties_passed == 0
    assert report.proof_certificate is None

    result = harness.get_verifier_result(state)

    for outcome in result.output_data[
        "property_results"
    ]:

        assert outcome["proof_status"] == "proven"

        assert (
            outcome["testing_status"]
            == "no_valid_input"
        )


async def test_jointly_infeasible_preconditions():

    constraints = PipelineHarness.make_constraints()

    constraints.append(
        FormalConstraint(
            constraint_id="PRE_002",
            description="Input must be negative.",
            expression="(< x 0)",
            constraint_type=ConstraintType.PRECONDITION,
            variables=["x"]
        )
    )

    harness = PipelineHarness(
        constraints=constraints
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    report = harness.get_report(state)

    assert report.status == VerificationStatus.ERROR
    assert report.properties_passed == 0

    assert "infeasible" in (
        report.error_message.lower()
    )


class SimulatedUnknownEngine(Z3VerificationEngine):

    def verify(self, obligation):

        result = super().verify(
            obligation
        )

        return replace(
            result,
            status=ProofStatus.UNKNOWN,
            feasibility_status="sat",
            counterexample_status="unknown",
            model=None,
            reason="Simulated solver timeout."
        )


async def test_solver_retry_recovery():

    def engine_factory(timeout):

        if timeout == 5000:

            return SimulatedUnknownEngine(
                timeout_ms=timeout
            )

        return Z3VerificationEngine(
            timeout_ms=timeout
        )

    engine = RetryingVerificationEngine(
        engine_factory=engine_factory,
        max_retries=1
    )

    verifier = VerifierAgent(
        verification_engine=engine,
        testing_engine=PropertyTestingEngine(
            max_examples=30
        )
    )

    harness = PipelineHarness(
        verifier=verifier
    )

    state = await harness.run()

    report = harness.get_report(state)

    assert report.status == VerificationStatus.PROVEN

    result = harness.get_verifier_result(state)

    for outcome in result.output_data[
        "property_results"
    ]:

        assert outcome["solver_attempts"] == 2

        assert outcome["attempt_timeouts_ms"] == [
            5000,
            10000
        ]


async def test_solver_retry_exhaustion():

    engine = RetryingVerificationEngine(
        engine_factory=SimulatedUnknownEngine,
        max_retries=2
    )

    harness = PipelineHarness(
        verifier=VerifierAgent(
            verification_engine=engine
        )
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    report = harness.get_report(state)

    assert report.status == VerificationStatus.UNKNOWN

    result = harness.get_verifier_result(state)

    for outcome in result.output_data[
        "property_results"
    ]:

        assert outcome["solver_attempts"] == 3

        assert outcome["attempt_timeouts_ms"] == [
            5000,
            10000,
            20000
        ]

        assert outcome["certificate"] is None


async def test_unsupported_symbolic_code():

    harness = PipelineHarness(
        source=(
            "def calculate(x):\n"
            "    return x * x\n"
        )
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    assert state["verification_reports"] == {}

    task = harness.get_tasks(
        state,
        AgentRole.VERIFIER
    )[0]

    assert task.status == TaskStatus.FAILED
    assert task.retry_count == 1

    results = harness.get_results(
        state,
        AgentRole.VERIFIER
    )

    assert len(results) == 2

    assert all(
        result.status == AgentResultStatus.FAILURE
        for result in results
    )


class TamperingVerifier(VerifierAgent):

    async def execute(self, task):

        result = await super().execute(
            task
        )

        result.output_data["property_results"][0][
            "certificate"
        ]["digest"] = "0" * 64

        return result


async def test_tampered_certificate_rejected():

    harness = PipelineHarness(
        verifier=TamperingVerifier()
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    assert state["verification_reports"] == {}

    assert any(
        "Proof certificate replay failed" in error
        for error in state["errors"]
    )


async def test_generated_source_never_executed(
    tmp_path
):

    marker = tmp_path / "executed.txt"

    source = (
        VALID_SOURCE
        + "\n"
        + f"open({str(marker)!r}, 'w').write('executed')\n"
    )

    harness = PipelineHarness(
        source=source
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    assert not marker.exists()

    assert state["verification_reports"] == {}


async def test_ambiguous_target_rejected():

    architecture = (
        PipelineHarness.make_architecture()
    )

    architecture.modules[0].public_interfaces = [
        "calculate",
        "helper"
    ]

    harness = PipelineHarness(
        architecture=architecture,
        source=(
            VALID_SOURCE
            + "\ndef helper(x):\n"
            + "    return x\n"
        )
    )

    state = await harness.run()

    harness.assert_verification_failed(
        state
    )

    assert state["verification_reports"] == {}


async def test_explicit_multi_module_verification():

    architecture = ArchitectureSchema(
        project_name="multi_module",
        project_description=(
            "Two independently verified arithmetic functions."
        ),
        modules=[
            ModuleSpec(
                name="calculator",
                purpose="Perform the primary calculation.",
                files=["calculator.py"],
                public_interfaces=["calculate"]
            ),
            ModuleSpec(
                name="adjustment",
                purpose="Perform the secondary calculation.",
                files=["adjustment.py"],
                public_interfaces=["adjust"],
                dependencies=["calculator"]
            )
        ],
        entrypoints=["adjustment"]
    )

    constraints = [
        FormalConstraint(
            constraint_id="PRE_X",
            description="First input must be non-negative.",
            expression="(>= x 0)",
            constraint_type=ConstraintType.PRECONDITION,
            variables=["x"]
        ),
        FormalConstraint(
            constraint_id="PRE_Y",
            description="Second input must be non-negative.",
            expression="(>= y 0)",
            constraint_type=ConstraintType.PRECONDITION,
            variables=["y"]
        ),
        FormalConstraint(
            constraint_id="POST_X",
            description="First result equals input plus one.",
            expression="(= result (+ x 1))",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "x"]
        ),
        FormalConstraint(
            constraint_id="POST_Y",
            description="Second result equals input plus two.",
            expression="(= result (+ y 2))",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "y"]
        )
    ]

    def plan_provider(
        architecture,
        specification,
        artifacts
    ):

        return VerificationPlan(
            specification_id=(
                specification.specification_id
            ),
            properties=[
                VerificationProperty(
                    target=VerificationTarget(
                        module_name="calculator",
                        file_path="calculator.py",
                        function_name="calculate",
                        parameters=["x"]
                    ),
                    constraint_id="POST_X",
                    precondition_ids=["PRE_X"]
                ),
                VerificationProperty(
                    target=VerificationTarget(
                        module_name="adjustment",
                        file_path="adjustment.py",
                        function_name="adjust",
                        parameters=["y"]
                    ),
                    constraint_id="POST_Y",
                    precondition_ids=["PRE_Y"]
                )
            ]
        )

    code_drafts = [
        ModuleCodeDraft(
            files=[
                GeneratedFile(
                    file_path="calculator.py",
                    content=VALID_SOURCE
                )
            ]
        ),
        ModuleCodeDraft(
            files=[
                GeneratedFile(
                    file_path="adjustment.py",
                    content=(
                        "def adjust(y):\n"
                        "    return y + 2\n"
                    )
                )
            ]
        )
    ]

    harness = PipelineHarness(
        architecture=architecture,
        constraints=constraints,
        code_drafts=code_drafts,
        verifier=VerifierAgent(
            plan_provider=plan_provider
        )
    )

    state = await harness.run()

    report = harness.get_report(state)

    assert report.status == VerificationStatus.PROVEN

    assert report.properties_checked == 2
    assert report.properties_passed == 2

    assert (
        state["current_stage"]
        == WorkflowStage.SECURITY_AUDIT
    )

    coder_tasks = harness.get_tasks(
        state,
        AgentRole.CODER
    )

    assert len(coder_tasks) == 2

    calculator = next(
        task
        for task in coder_tasks
        if task.input_data["module_name"] == "calculator"
    )

    adjustment = next(
        task
        for task in coder_tasks
        if task.input_data["module_name"] == "adjustment"
    )

    assert calculator.task_id in adjustment.dependencies

    dependency_artifacts = adjustment.input_data[
        "dependency_artifacts"
    ]

    assert len(dependency_artifacts) == 1

    assert (
        dependency_artifacts[0]["module_name"]
        == "calculator"
    )

    verifier_task = harness.get_tasks(
        state,
        AgentRole.VERIFIER
    )[0]

    assert calculator.task_id in verifier_task.dependencies
    assert adjustment.task_id in verifier_task.dependencies


async def test_invalid_formal_specification_stops_pipeline():

    harness = PipelineHarness(
        precondition="(and (> x 0) (< x 0))"
    )

    state = await harness.run()

    assert (
        state["workflow_status"]
        == WorkflowStatus.FAILED
    )

    assert (
        state["current_stage"]
        == WorkflowStage.FORMAL_SPECIFICATION
    )

    assert not harness.get_tasks(
        state,
        AgentRole.CODER
    )

    assert not harness.get_tasks(
        state,
        AgentRole.VERIFIER
    )


async def test_invalid_python_stops_pipeline():

    harness = PipelineHarness(
        source="def calculate(x) return x"
    )

    state = await harness.run()

    assert (
        state["workflow_status"]
        == WorkflowStatus.FAILED
    )

    assert (
        state["current_stage"]
        == WorkflowStage.CODING
    )

    assert not harness.get_tasks(
        state,
        AgentRole.VERIFIER
    )


async def test_verification_payload_json_serializable():

    harness = PipelineHarness()

    state = await harness.run()

    result = harness.get_verifier_result(
        state
    )

    serialized = json.dumps(
        result.output_data
    )

    restored = json.loads(
        serialized
    )

    assert restored == result.output_data
