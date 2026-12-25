import json

from foundry.core.verification_failure_classifier import VerificationFailureClassifier
from foundry.schemas.proof_evidence import CounterexampleEvidence
from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


class CounterexampleFeedbackBuilder:
    @staticmethod
    def build(
        report: VerificationReport,
        plan: VerificationPlan,
    ) -> list[RepairFeedback]:
        """Build repair feedback from a synchronized verification report."""
        if VerificationFailureClassifier.classify(report) != "counterexample":
            raise ValueError("Expected a counterexample verification report")

        properties = {prop.property_id: prop for prop in plan.properties}
        feedback: list[RepairFeedback] = []

        for raw_evidence in report.counterexamples:
            evidence = CounterexampleEvidence.model_validate(raw_evidence)

            if (
                evidence.plan_id != plan.plan_id
                or evidence.specification_id != plan.specification_id
            ):
                raise ValueError("Counterexample belongs to a different plan or specification")

            prop = properties.get(evidence.property_id)
            if prop is None or prop.constraint_id != evidence.constraint_id:
                raise ValueError("Counterexample does not match a verification property")

            inputs = json.dumps(evidence.inputs, sort_keys=True)
            feedback.append(
                RepairFeedback(
                    source="verification",
                    source_task_id=report.task_id,
                    check_name=prop.constraint_id,
                    file_path=prop.target.file_path,
                    message=(
                        f"{prop.target.function_name} with inputs {inputs} "
                        f"returned {evidence.actual_result}, violating "
                        f"postcondition {prop.constraint_id}."
                    ),
                )
            )

        return feedback