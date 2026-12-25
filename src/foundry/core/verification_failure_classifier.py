from typing import Literal

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
)


VerificationFailureKind = Literal[
    "counterexample",
    "inconclusive",
    "verifier_error",
]


class VerificationFailureClassifier:
    _by_status: dict[VerificationStatus, VerificationFailureKind | None] = {
        VerificationStatus.PROVEN: None,
        VerificationStatus.COUNTEREXAMPLE_FOUND: "counterexample",
        VerificationStatus.UNKNOWN: "inconclusive",
        VerificationStatus.ERROR: "verifier_error",
    }

    @classmethod
    def classify(cls, report: VerificationReport) -> VerificationFailureKind | None:
        return cls._by_status[VerificationStatus(report.status)]