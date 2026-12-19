from collections.abc import Callable
from dataclasses import replace
from time import perf_counter

from foundry.agents.proof_obligation_builder import (
    ProofObligation
)

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofCheckResult,
    ProofStatus
)


class RetryingVerificationEngine(Z3VerificationEngine):

    def __init__(
        self,
        timeout_ms: int = 5000,
        max_retries: int = 2,
        max_timeout_ms: int = 20000,
        backoff_factor: int = 2,
        engine_factory: Callable[
            [int], Z3VerificationEngine
        ] | None = None
    ):

        super().__init__(
            timeout_ms=timeout_ms
        )

        if max_retries < 0:
            raise ValueError(
                "Maximum retries cannot be negative."
            )

        if max_timeout_ms < timeout_ms:
            raise ValueError(
                "Maximum timeout cannot be below initial timeout."
            )

        if backoff_factor < 2:
            raise ValueError(
                "Backoff factor must be at least two."
            )

        self.max_retries = max_retries
        self.max_timeout_ms = max_timeout_ms
        self.backoff_factor = backoff_factor

        self.engine_factory = (
            engine_factory or Z3VerificationEngine
        )

    def verify(
        self,
        obligation: ProofObligation
    ) -> ProofCheckResult:

        started_at = perf_counter()

        timeout = self.timeout_ms

        attempt_timeouts = []

        for attempt in range(
            self.max_retries + 1
        ):

            engine = self.engine_factory(
                timeout
            )

            attempt_timeouts.append(timeout)

            result = engine.verify(
                obligation
            )

            if not self.should_retry(
                result,
                attempt,
                timeout
            ):
                break

            timeout = self.next_timeout(
                timeout
            )

        reason = result.reason

        if result.status == ProofStatus.UNKNOWN:

            reason = (
                "Verification inconclusive after "
                f"{len(attempt_timeouts)} solver attempt(s). "
                f"{reason or 'Unknown solver reason.'}"
            )

        return replace(
            result,
            reason=reason,
            solver_attempts=len(attempt_timeouts),
            attempt_timeouts_ms=tuple(
                attempt_timeouts
            ),
            execution_time_ms=(
                perf_counter() - started_at
            ) * 1000
        )

    def should_retry(
        self,
        result: ProofCheckResult,
        attempt: int,
        timeout: int
    ) -> bool:

        return (
            result.status == ProofStatus.UNKNOWN
            and attempt < self.max_retries
            and timeout < self.max_timeout_ms
        )

    def next_timeout(
        self,
        current_timeout: int
    ) -> int:

        return min(
            current_timeout * self.backoff_factor,
            self.max_timeout_ms
        )
