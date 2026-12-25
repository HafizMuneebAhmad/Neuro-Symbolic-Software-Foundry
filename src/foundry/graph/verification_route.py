from typing import Literal

from foundry.core.verification_failure_classifier import VerificationFailureClassifier
from foundry.schemas.verification_report import VerificationReport


VerificationRoute = Literal["success", "repair", "failed"]


class VerificationRouter:
    @staticmethod
    def select(report: VerificationReport) -> VerificationRoute:
        """Select a route for the current synchronized verifier report."""
        failure = VerificationFailureClassifier.classify(report)

        if failure is None:
            return "success"
        if failure == "counterexample":
            return "repair"
        return "failed"