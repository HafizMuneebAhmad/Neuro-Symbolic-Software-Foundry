from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus
)


class VerificationFailureHandler:

    @staticmethod
    def build_reason(
        report: VerificationReport
    ) -> str:

        status = VerificationStatus(
            report.status
        )

        prefix = (
            f"Verification not proven: {status.value}"
        )

        if status == VerificationStatus.COUNTEREXAMPLE_FOUND:

            constraints = sorted({
                item["constraint_id"]
                for item in report.counterexamples
                if "constraint_id" in item
            })

            return (
                f"{prefix}. "
                f"Violated constraints: {', '.join(constraints)}. "
                "Code revision required."
            )

        if status == VerificationStatus.UNKNOWN:

            return (
                f"{prefix}. "
                "Verification remains inconclusive. "
                "Inspect property results and solver attempts."
            )

        if status == VerificationStatus.ERROR:

            return (
                f"{prefix}. "
                f"{report.error_message}"
            )

        raise ValueError(
            "Proven report cannot be treated as a failure."
        )
