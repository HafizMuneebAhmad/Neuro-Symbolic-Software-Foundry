from time import perf_counter
from uuid import UUID

from foundry.graph.state import FoundryState
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStage, WorkflowStatus

from foundry.agents.verifier_agent import VerifierAgent
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.concrete_evaluator import ConcreteEvaluator

from foundry.agents.proof_obligation_builder import (
    ProofObligation,
    ProofObligationBuilder
)

from foundry.agents.proof_evidence import (
    ProofCertificateBuilder,
    CounterexampleExtractor
)

from foundry.agents.z3_verification_engine import ProofStatus
from foundry.agents.property_testing_engine import PropertyTestingStatus

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

from foundry.schemas.agent_result import (
    AgentResult,
    AgentResultStatus
)

from foundry.schemas.verification_report import VerificationReport
from foundry.schemas.verification_property import VerificationPlan

from foundry.schemas.proof_evidence import (
    ProofCertificate,
    CounterexampleEvidence
)

from foundry.agents.retrying_verification_engine import (
    RetryingVerificationEngine
)



class VerificationReportStateSynchronizer:

    @classmethod
    def synchronize(
        cls,
        state: FoundryState,
        task_id: UUID
    ) -> FoundryState:

        FoundryStateValidator.validate(state)
        cls.validate_stage(state)

        task = cls.resolve_task(
            state,
            task_id
        )

        result = cls.resolve_result(
            state,
            task_id
        )

        cls.validate_task_payload(
            state,
            task
        )

        report = VerificationReport.model_validate(
            result.output_data["verification_report"]
        )

        plan = VerificationPlan.model_validate(
            result.output_data["verification_plan"]
        )

        property_results = result.output_data[
            "property_results"
        ]

        cls.validate_report_identity(
            state,
            task,
            report
        )

        specification = state["formal_specification"]
        architecture = state["architecture"]

        plan.validate_against(specification)

        VerifierAgent.validate_targets(
            architecture,
            plan
        )

        artifacts = CodeArtifactCollector.collect(
            state
        )

        project_files = CodeArtifactCollector.assemble(
            artifacts
        )

        obligations = ProofObligationBuilder().build(
            specification,
            plan,
            artifacts
        )

        cls.validate_property_results(
            obligations,
            property_results,
            project_files
        )

        cls.validate_report_aggregation(
            task,
            report,
            property_results
        )

        return StateTransaction.apply(
            state,
            {
                "verification_reports": {
                    str(report.report_id): report
                }
            }
        )

    @staticmethod
    def validate_stage(
        state: FoundryState
    ) -> None:

        if (
            state["current_stage"]
            != WorkflowStage.VERIFICATION
        ):
            raise ValueError(
                "Verification stage is required."
            )

        if (
            state["workflow_status"]
            != WorkflowStatus.RUNNING
        ):
            raise ValueError(
                "Running workflow is required."
            )

        if state.get("architecture") is None:
            raise ValueError(
                "Architecture is required."
            )

        if state.get("formal_specification") is None:
            raise ValueError(
                "Formal specification is required."
            )

    @staticmethod
    def resolve_task(
        state: FoundryState,
        task_id: UUID
    ) -> AgentTask:

        task = state["tasks"].get(
            str(task_id)
        )

        if task is None:
            raise KeyError(
                f"Verifier task not found: {task_id}"
            )

        if task.assigned_to != AgentRole.VERIFIER:
            raise ValueError(
                "Invalid verifier task role."
            )

        if task.status != TaskStatus.COMPLETED:
            raise ValueError(
                "Verifier task must be completed."
            )

        return task

    @staticmethod
    def resolve_result(
        state: FoundryState,
        task_id: UUID
    ) -> AgentResult:

        results = [
            result
            for result in state["agent_results"].values()
            if result.task_id == task_id
            and result.agent == AgentRole.VERIFIER
            and result.status == AgentResultStatus.SUCCESS
        ]

        if len(results) != 1:
            raise ValueError(
                "Exactly one successful verifier result "
                "is required."
            )

        result = results[0]

        required_keys = {
            "verification_plan",
            "verification_report",
            "property_results"
        }

        if not required_keys.issubset(
            result.output_data
        ):
            raise ValueError(
                "Incomplete verifier result payload."
            )

        return result

    @staticmethod
    def validate_task_payload(
        state: FoundryState,
        task: AgentTask
    ) -> None:

        requirement, architecture, specification, artifacts = (
            VerifierAgent.parse_inputs(task)
        )

        if requirement != state["requirement"]:
            raise ValueError(
                "Verifier requirement mismatch."
            )

        if architecture != state["architecture"]:
            raise ValueError(
                "Verifier architecture mismatch."
            )

        if specification != state["formal_specification"]:
            raise ValueError(
                "Verifier specification mismatch."
            )

        current_artifacts = (
            CodeArtifactCollector.collect(state)
        )

        if artifacts != current_artifacts:
            raise ValueError(
                "Verifier code artifacts mismatch."
            )

    @staticmethod
    def validate_report_identity(
        state: FoundryState,
        task: AgentTask,
        report: VerificationReport
    ) -> None:

        if report.task_id != task.task_id:
            raise ValueError(
                "Verification report task identity mismatch."
            )

        if report.verifier != AgentRole.VERIFIER:
            raise ValueError(
                "Invalid report verifier."
            )

        reports = state["verification_reports"]

        if str(report.report_id) in reports:
            raise ValueError(
                "Verification report already exists."
            )

        if any(
            existing.task_id == task.task_id
            for existing in reports.values()
        ):
            raise ValueError(
                "Verifier task already has a report."
            )

    @classmethod
    def validate_property_results(
        cls,
        obligations: list[ProofObligation],
        property_results: list[dict],
        project_files: dict[str, str]
    ) -> None:

        if not isinstance(property_results, list):
            raise ValueError(
                "Invalid property results payload."
            )

        if len(property_results) != len(obligations):
            raise ValueError(
                "Incomplete property result coverage."
            )

        certificate_builder = ProofCertificateBuilder(
            RetryingVerificationEngine()
            )

        evaluator = ConcreteEvaluator()

        for obligation, outcome in zip(
            obligations,
            property_results
        ):

            cls.validate_property_identity(
                obligation,
                outcome
            )

            cls.validate_property_status(
                outcome
            )

            certificate_data = outcome["certificate"]
            counterexample_data = outcome["counterexample"]

            if certificate_data is not None:

                certificate = ProofCertificate.model_validate(
                    certificate_data
                )

                if not certificate_builder.verify(
                    certificate,
                    obligation
                ):
                    raise ValueError(
                        "Proof certificate replay failed."
                    )

            if counterexample_data is not None:

                evidence = CounterexampleEvidence.model_validate(
                    counterexample_data
                )

                cls.validate_evidence_identity(
                    obligation,
                    evidence
                )

                CounterexampleExtractor.validate_counterexample(
                    obligation,
                    evidence.inputs,
                    evidence.actual_result
                )

                path = CodeFileValidator.normalize_path(
                    obligation.property.target.file_path
                )

                function = evaluator.prepare(
                    project_files[path],
                    obligation.property.target
                )

                actual_result = evaluator.evaluate(
                    function,
                    evidence.inputs
                )

                if actual_result != evidence.actual_result:
                    raise ValueError(
                        "Counterexample concrete replay failed."
                    )

    @staticmethod
    def validate_property_identity(
        obligation: ProofObligation,
        outcome: dict
    ) -> None:

        if not isinstance(outcome, dict):
            raise ValueError(
                "Invalid property result."
            )

        if outcome.get("property_id") != str(
            obligation.property_id
        ):
            raise ValueError(
                "Property result identity mismatch."
            )

        if outcome.get("constraint_id") != (
            obligation.constraint_id
        ):
            raise ValueError(
                "Property constraint identity mismatch."
            )

        expected_target = (
            obligation.property.target.model_dump(
                mode="json"
            )
        )

        if outcome.get("target") != expected_target:
            raise ValueError(
                "Property verification target mismatch."
            )

    @staticmethod
    def validate_property_status(
        outcome: dict
    ) -> None:

        proof = ProofStatus(
            outcome["proof_status"]
        )

        testing = PropertyTestingStatus(
            outcome["testing_status"]
        )

        feasibility = outcome["feasibility_status"]
        counterexample_status = outcome["counterexample_status"]

        valid_solver_states = {
            ProofStatus.PROVEN: {
                ("sat", "unsat")
            },
            ProofStatus.DISPROVEN: {
                ("sat", "sat")
            },
            ProofStatus.INFEASIBLE: {
                ("unsat", None)
            },
            ProofStatus.UNKNOWN: {
                ("unknown", None),
                ("sat", "unknown")
            }
        }

        if (
            feasibility,
            counterexample_status
        ) not in valid_solver_states[proof]:

            raise ValueError(
                "Inconsistent proof solver status."
            )

        tested = outcome["tested_examples"]
        valid = outcome["valid_examples"]
        passed = outcome["passed"]

        if (
            type(tested) is not int
            or type(valid) is not int
            or tested < 0
            or valid < 0
            or valid > tested
        ):
            raise ValueError(
                "Invalid property testing counts."
            )

        if type(passed) is not bool:
            raise ValueError(
                "Invalid property passed flag."
            )

        if (
            testing == PropertyTestingStatus.NO_VALID_INPUT
            and valid != 0
        ):
            raise ValueError(
                "Inconsistent valid input count."
            )

        if (
            testing != PropertyTestingStatus.NO_VALID_INPUT
            and valid == 0
        ):
            raise ValueError(
                "Property testing requires valid inputs."
            )

        certificate = outcome["certificate"]
        counterexample = outcome["counterexample"]
        error = outcome["error"]

        if error is not None and (
            not isinstance(error, str)
            or not error.strip()
        ):
            raise ValueError(
                "Invalid property verification error."
            )

        expected_error = (
            proof == ProofStatus.INFEASIBLE
            or testing == PropertyTestingStatus.TRANSLATION_MISMATCH
            or (
                proof == ProofStatus.PROVEN
                and testing == PropertyTestingStatus.COUNTEREXAMPLE
            )
        )

        if expected_error and error is None:
            raise ValueError(
                "Missing property verification error."
            )

        expected_passed = (
            proof == ProofStatus.PROVEN
            and testing == PropertyTestingStatus.NO_COUNTEREXAMPLE
            and error is None
        )

        if passed != expected_passed:
            raise ValueError(
                "Inconsistent property passed flag."
            )

        if passed:

            if certificate is None:
                raise ValueError(
                    "Passed property requires proof certificate."
                )

            if counterexample is not None:
                raise ValueError(
                    "Passed property cannot contain a counterexample."
                )

        elif certificate is not None:

            raise ValueError(
                "Unpassed property cannot contain a certificate."
            )

        if error is not None and counterexample is not None:
            raise ValueError(
                "Invalid counterexample for erroneous property."
            )

        expected_counterexample = (
            error is None
            and (
                proof == ProofStatus.DISPROVEN
                or (
                    proof == ProofStatus.UNKNOWN
                    and testing == PropertyTestingStatus.COUNTEREXAMPLE
                )
            )
        )

        if expected_counterexample != (
            counterexample is not None
        ):
            raise ValueError(
                "Inconsistent counterexample evidence."
            )

    @staticmethod
    def validate_evidence_identity(
        obligation: ProofObligation,
        evidence: CounterexampleEvidence
    ) -> None:

        actual = (
            evidence.specification_id,
            evidence.plan_id,
            evidence.property_id,
            evidence.constraint_id
        )

        expected = (
            obligation.specification_id,
            obligation.plan_id,
            obligation.property_id,
            obligation.constraint_id
        )

        if actual != expected:
            raise ValueError(
                "Counterexample evidence identity mismatch."
            )

    @staticmethod
    def validate_report_aggregation(
        task: AgentTask,
        report: VerificationReport,
        property_results: list[dict]
    ) -> None:

        expected = VerifierAgent.build_report(
            task,
            property_results,
            perf_counter()
        )

        fields = {
            "task_id",
            "verifier",
            "status",
            "solver_status",
            "proof_certificate",
            "counterexamples",
            "properties_checked",
            "properties_passed",
            "error_message"
        }

        actual_payload = report.model_dump(
            mode="json",
            include=fields
        )

        expected_payload = expected.model_dump(
            mode="json",
            include=fields
        )

        if actual_payload != expected_payload:
            raise ValueError(
                "Verification report aggregation mismatch."
            )
