import json
import asyncio

from collections.abc import Callable
from time import perf_counter

from foundry.agents.base_agent import BaseAgent
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.coder_output_validator import CoderOutputValidator
from foundry.agents.python_ast_validator import PythonASTValidator
from foundry.agents.verification_plan_factory import VerificationPlanFactory

from foundry.agents.proof_obligation_builder import (
    ProofObligation,
    ProofObligationBuilder
)

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofStatus
)

from foundry.agents.property_testing_engine import (
    PropertyTestingEngine,
    PropertyTestingStatus
)

from foundry.agents.proof_evidence import (
    CounterexampleExtractor,
    ProofCertificateBuilder
)

from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.proof_evidence import CounterexampleEvidence

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus
)

from foundry.agents.retrying_verification_engine import (
    RetryingVerificationEngine
)



PlanProvider = Callable[
    [
        ArchitectureSchema,
        FormalSpecification,
        list[ModuleCodeArtifact]
    ],
    VerificationPlan
]


class VerifierAgent(BaseAgent):

    def __init__(
        self,
        obligation_builder: ProofObligationBuilder | None = None,
        verification_engine: Z3VerificationEngine | None = None,
        testing_engine: PropertyTestingEngine | None = None,
        plan_provider: PlanProvider | None = None
    ):

        self.obligation_builder = (
            obligation_builder or ProofObligationBuilder()
        )

        self.verification_engine = (
            verification_engine or Z3VerificationEngine()
        )

        self.testing_engine = (
            testing_engine or PropertyTestingEngine()
        )

        self.plan_provider = (
            plan_provider or VerificationPlanFactory.create
        )

        self.certificate_builder = ProofCertificateBuilder(
            self.verification_engine
        )
        
        self.verification_engine = (
            verification_engine or RetryingVerificationEngine()
        )


    @property
    def role(self) -> AgentRole:
        return AgentRole.VERIFIER

    async def execute(
        self,
        task: AgentTask
    ) -> AgentResult:

        self.validate_task(task)

        started_at = perf_counter()

        requirement, architecture, specification, artifacts = (
            self.parse_inputs(task)
        )

        project_files = self.validate_artifacts(
            requirement,
            architecture,
            artifacts
        )

        plan = self.plan_provider(
            architecture,
            specification,
            artifacts
        )

        plan.validate_against(specification)

        self.validate_targets(
            architecture,
            plan
        )

        obligations = self.obligation_builder.build(
            specification,
            plan,
            artifacts
        )

        property_results = []

        for obligation in obligations:

            path = CodeFileValidator.normalize_path(
                obligation.property.target.file_path
            )

            outcome = self.verify_property(
                obligation,
                project_files[path]
            )

            property_results.append(outcome)

            await asyncio.sleep(0)

        report = self.build_report(
            task,
            property_results,
            started_at
        )

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            execution_time_ms=(
                perf_counter() - started_at
            ) * 1000,
            output_data={
                "verification_plan": plan.model_dump(
                    mode="json"
                ),
                "verification_report": report.model_dump(
                    mode="json"
                ),
                "property_results": property_results
            }
        )

    @staticmethod
    def parse_inputs(task: AgentTask):

        payload = task.input_data

        required_keys = {
            "requirement",
            "architecture",
            "formal_specification",
            "code_artifacts"
        }

        if not required_keys.issubset(payload):
            raise ValueError(
                "Incomplete verifier task payload."
            )

        requirement = RequirementInput.model_validate(
            payload["requirement"]
        )

        architecture = ArchitectureSchema.model_validate(
            payload["architecture"]
        )

        specification = FormalSpecification.model_validate(
            payload["formal_specification"]
        )

        artifacts = [
            ModuleCodeArtifact.model_validate(item)
            for item in payload["code_artifacts"]
        ]

        expected_dependencies = [
            specification.task_id,
            *[artifact.task_id for artifact in artifacts]
        ]

        if len(expected_dependencies) != len(
            set(expected_dependencies)
        ):
            raise ValueError(
                "Duplicate artifact task identity."
            )

        if set(task.dependencies) != set(
            expected_dependencies
        ):
            raise ValueError(
                "Verifier dependency identity mismatch."
            )

        return (
            requirement,
            architecture,
            specification,
            artifacts
        )

    @staticmethod
    def validate_artifacts(
        requirement: RequirementInput,
        architecture: ArchitectureSchema,
        artifacts: list[ModuleCodeArtifact]
    ) -> dict[str, str]:

        modules = {
            module.name: module
            for module in architecture.modules
        }

        artifact_modules = {
            artifact.module_name
            for artifact in artifacts
        }

        if artifact_modules != set(modules):
            raise ValueError(
                "Incomplete architecture artifact coverage."
            )

        project_files = CodeArtifactCollector.assemble(
            artifacts
        )

        for artifact in artifacts:

            CoderOutputValidator.validate(
                modules[artifact.module_name],
                artifact,
                requirement.target_language
            )

        return project_files

    @staticmethod
    def validate_targets(
        architecture: ArchitectureSchema,
        plan: VerificationPlan
    ) -> None:

        modules = {
            module.name: module
            for module in architecture.modules
        }

        for prop in plan.properties:

            module = modules.get(
                prop.target.module_name
            )

            if module is None:
                raise ValueError(
                    "Unknown verification target module."
                )

            public_interface_names = {
                PythonASTValidator.declared_interface_name(interface)
                for interface in module.public_interfaces
            }

            if prop.target.function_name not in public_interface_names:
                raise ValueError(
                    "Verification target is not a public interface."
                )

    def verify_property(
        self,
        obligation: ProofObligation,
        source: str
    ) -> dict:

        proof = self.verification_engine.verify(
            obligation
        )

        testing = self.testing_engine.check(
            obligation,
            source
        )

        outcome = {
            "property_id": str(obligation.property_id),
            "constraint_id": obligation.constraint_id,
            "target": (
                obligation.property.target.model_dump(
                    mode="json"
                )
            ),
            "proof_status": proof.status.value,
            "feasibility_status": proof.feasibility_status,
            "counterexample_status": proof.counterexample_status,
            "testing_status": testing.status.value,
            "tested_examples": testing.tested_examples,
            "valid_examples": testing.valid_examples,
            "execution_time_ms": proof.execution_time_ms,
            "passed": False,
            "certificate": None,
            "counterexample": None,
            "reason": proof.reason,
            "error": None,
            "solver_attempts": proof.solver_attempts,
            "attempt_timeouts_ms": list(
                proof.attempt_timeouts_ms
            ),

        }

        if (
            testing.status
            == PropertyTestingStatus.TRANSLATION_MISMATCH
        ):

            outcome["error"] = (
                "Concrete and symbolic implementations disagree."
            )

            return outcome

        if proof.status == ProofStatus.INFEASIBLE:

            outcome["error"] = (
                "Verification assumptions are infeasible."
            )

            return outcome

        if proof.status == ProofStatus.PROVEN:

            if (
                testing.status
                == PropertyTestingStatus.COUNTEREXAMPLE
            ):

                outcome["error"] = (
                    "Property testing contradicts formal proof."
                )

                return outcome

            if (
                testing.status
                == PropertyTestingStatus.NO_VALID_INPUT
            ):

                outcome["reason"] = (
                    "No valid concrete input was sampled."
                )

                return outcome

            certificate = self.certificate_builder.build(
                obligation,
                proof
            )

            outcome["certificate"] = certificate.model_dump(
                mode="json"
            )

            outcome["passed"] = True

            return outcome

        if proof.status == ProofStatus.DISPROVEN:

            evidence = CounterexampleExtractor.extract(
                obligation,
                proof
            )

            if not self.confirm_counterexample(
                obligation,
                source,
                evidence
            ):

                outcome["error"] = (
                    "Symbolic counterexample failed concrete validation."
                )

                return outcome

            outcome["counterexample"] = evidence.model_dump(
                mode="json"
            )

            return outcome

        if (
            testing.status
            == PropertyTestingStatus.COUNTEREXAMPLE
        ):

            if testing.actual_result is None:
                outcome['counterexample'] = {
                    'specification_id': str(obligation.specification_id),
                    'plan_id': str(obligation.plan_id),
                    'property_id': str(obligation.property_id),
                    'constraint_id': obligation.constraint_id,
                    'inputs': testing.counterexample,
                    'actual_result': None,
                    'execution_error': 'Generated function raised for an allowed input.',
                }
                return outcome

            if (
                testing.counterexample is None
                or testing.actual_result is None
            ):
                raise ValueError(
                    "Incomplete testing counterexample."
                )

            CounterexampleExtractor.validate_counterexample(
                obligation,
                testing.counterexample,
                testing.actual_result
            )

            evidence = CounterexampleEvidence(
                specification_id=obligation.specification_id,
                plan_id=obligation.plan_id,
                property_id=obligation.property_id,
                constraint_id=obligation.constraint_id,
                inputs=testing.counterexample,
                actual_result=testing.actual_result
            )

            outcome["counterexample"] = evidence.model_dump(
                mode="json"
            )

        return outcome

    def confirm_counterexample(
        self,
        obligation: ProofObligation,
        source: str,
        evidence: CounterexampleEvidence
    ) -> bool:

        evaluator = self.testing_engine.evaluator

        function = evaluator.prepare(
            source,
            obligation.property.target
        )

        concrete_result = evaluator.evaluate(
            function,
            evidence.inputs
        )

        return concrete_result == evidence.actual_result

    @staticmethod
    def build_report(
        task: AgentTask,
        property_results: list[dict],
        started_at: float
    ) -> VerificationReport:

        if not property_results:
            raise ValueError(
                "No property verification results."
            )

        checked = len(property_results)

        passed = sum(
            result["passed"]
            for result in property_results
        )

        counterexamples = [
            result["counterexample"]
            for result in property_results
            if result["counterexample"] is not None
        ]

        certificates = [
            result["certificate"]
            for result in property_results
            if result["certificate"] is not None
        ]

        errors = [
            f'{result["constraint_id"]}: {result["error"]}'
            for result in property_results
            if result["error"] is not None
        ]

        proof_certificate = None
        error_message = None

        if errors:

            status = VerificationStatus.ERROR
            solver_status = SolverStatus.UNKNOWN
            error_message = "; ".join(errors)

        elif counterexamples:

            status = VerificationStatus.COUNTEREXAMPLE_FOUND

            solver_status = (
                SolverStatus.SAT
                if any(
                    result["counterexample_status"] == "sat"
                    and result["counterexample"] is not None
                    for result in property_results
                )
                else SolverStatus.UNKNOWN
            )

        elif passed == checked:

            if len(certificates) != checked:
                raise ValueError(
                    "Incomplete proof certificate coverage."
                )

            status = VerificationStatus.PROVEN
            solver_status = SolverStatus.UNSAT

            proof_certificate = json.dumps(
                certificates,
                sort_keys=True,
                separators=(",", ":")
            )

        else:

            status = VerificationStatus.UNKNOWN
            solver_status = SolverStatus.UNKNOWN

        return VerificationReport(
            task_id=task.task_id,
            verifier=AgentRole.VERIFIER,
            status=status,
            solver_status=solver_status,
            proof_certificate=proof_certificate,
            counterexamples=counterexamples,
            properties_checked=checked,
            properties_passed=passed,
            execution_time_ms=(
                perf_counter() - started_at
            ) * 1000,
            error_message=error_message
        )
