import hashlib
import json
from hmac import compare_digest

import z3

from foundry.agents.proof_obligation_builder import (
    ProofObligation
)

from foundry.agents.z3_verification_engine import (
    Z3VerificationEngine,
    ProofCheckResult,
    ProofStatus
)

from foundry.schemas.proof_evidence import (
    CounterexampleEvidence,
    ProofCertificate
)


class ProofEvidenceError(ValueError):
    pass


class ProofEvidenceValidator:

    @staticmethod
    def validate_identity(
        obligation: ProofObligation,
        result: ProofCheckResult
    ) -> None:

        expected = (
            obligation.specification_id,
            obligation.plan_id,
            obligation.property_id,
            obligation.constraint_id
        )

        actual = (
            result.specification_id,
            result.plan_id,
            result.property_id,
            result.constraint_id
        )

        if expected != actual:
            raise ProofEvidenceError(
                "Proof result identity mismatch."
            )


class CounterexampleExtractor:

    @classmethod
    def extract(
        cls,
        obligation: ProofObligation,
        result: ProofCheckResult
    ) -> CounterexampleEvidence:

        ProofEvidenceValidator.validate_identity(
            obligation,
            result
        )

        if (
            result.status != ProofStatus.DISPROVEN
            or result.feasibility_status != "sat"
            or result.counterexample_status != "sat"
        ):
            raise ProofEvidenceError(
                "Disproven property is required."
            )

        if result.model is None:
            raise ProofEvidenceError(
                "Counterexample model is missing."
            )

        model = result.model

        inputs = {
            name: cls.extract_integer(
                model,
                symbol
            )
            for name, symbol in
            obligation.symbolic_function.parameters.items()
        }

        actual_result = cls.extract_integer(
            model,
            obligation.result_symbol
        )

        cls.validate_counterexample(
            obligation,
            inputs,
            actual_result
        )

        return CounterexampleEvidence(
            specification_id=obligation.specification_id,
            plan_id=obligation.plan_id,
            property_id=obligation.property_id,
            constraint_id=obligation.constraint_id,
            inputs=inputs,
            actual_result=actual_result
        )

    @staticmethod
    def extract_integer(
        model: z3.ModelRef,
        symbol: z3.ArithRef
    ) -> int:

        value = model.eval(
            symbol,
            model_completion=True
        )

        if not z3.is_int_value(value):
            raise ProofEvidenceError(
                f"Non-integer model value: {symbol}"
            )

        return value.as_long()

    @staticmethod
    def validate_counterexample(
        obligation: ProofObligation,
        inputs: dict[str, int],
        actual_result: int
    ) -> None:

        parameters = obligation.symbolic_function.parameters

        if set(inputs) != set(parameters):
            raise ProofEvidenceError(
                "Counterexample parameter mismatch."
            )

        substitutions = [
            (
                symbol,
                z3.IntVal(inputs[name])
            )
            for name, symbol in parameters.items()
        ]

        substitutions.append(
            (
                obligation.result_symbol,
                z3.IntVal(actual_result)
            )
        )

        assumptions = z3.simplify(
            z3.substitute(
                obligation.assumptions,
                *substitutions
            )
        )

        implementation = z3.simplify(
            z3.substitute(
                obligation.implementation_relation,
                *substitutions
            )
        )

        postcondition = z3.simplify(
            z3.substitute(
                obligation.postcondition,
                *substitutions
            )
        )

        if not z3.is_true(assumptions):
            raise ProofEvidenceError(
                "Counterexample violates proof assumptions."
            )

        if not z3.is_true(implementation):
            raise ProofEvidenceError(
                "Counterexample violates implementation relation."
            )

        if not z3.is_false(postcondition):
            raise ProofEvidenceError(
                "Counterexample does not violate postcondition."
            )


class ProofCertificateBuilder:

    def __init__(
        self,
        engine: Z3VerificationEngine | None = None
    ):
        self.engine = (
            engine
            if engine is not None
            else Z3VerificationEngine()
        )

    def build(
        self,
        obligation: ProofObligation,
        result: ProofCheckResult
    ) -> ProofCertificate:

        ProofEvidenceValidator.validate_identity(
            obligation,
            result
        )

        if (
            result.status != ProofStatus.PROVEN
            or result.feasibility_status != "sat"
            or result.counterexample_status != "unsat"
            or result.model is not None
        ):
            raise ProofEvidenceError(
                "A proven property is required."
            )

        certificate = self.create_certificate(
            obligation
        )

        if not self.verify(
            certificate,
            obligation
        ):
            raise ProofEvidenceError(
                "Proof certificate replay failed."
            )

        return certificate

    def create_certificate(
        self,
        obligation: ProofObligation
    ) -> ProofCertificate:

        payload = {
            "specification_id": str(
                obligation.specification_id
            ),
            "plan_id": str(obligation.plan_id),
            "property_id": str(obligation.property_id),
            "constraint_id": obligation.constraint_id,
            "certificate_type": "solver_replay_v1",
            "solver": "z3",
            "theory": "QF_LIA",
            "solver_version": z3.get_version_string(),
            "feasibility_query": self.serialize_query(
                obligation.feasibility_condition()
            ),
            "counterexample_query": self.serialize_query(
                obligation.counterexample_condition()
            ),
            "feasibility_status": "sat",
            "counterexample_status": "unsat"
        }

        return ProofCertificate(
            **payload,
            digest=self.compute_digest(payload)
        )

    def verify(
        self,
        certificate: ProofCertificate,
        obligation: ProofObligation
    ) -> bool:

        payload = certificate.model_dump(
            mode="json",
            exclude={"digest"}
        )

        actual_digest = self.compute_digest(
            payload
        )

        if not compare_digest(
            actual_digest,
            certificate.digest
        ):
            return False

        expected = self.create_certificate(
            obligation
        )

        if certificate != expected:
            return False

        result = self.engine.verify(
            obligation
        )

        return (
            result.status == ProofStatus.PROVEN
            and result.feasibility_status == "sat"
            and result.counterexample_status == "unsat"
            and result.model is None
        )

    @staticmethod
    def serialize_query(
        expression: z3.BoolRef
    ) -> str:

        from z3.z3util import get_vars

        variables = sorted(
            get_vars(expression),
            key=lambda variable: variable.sexpr()
        )

        declarations = [
            f"(declare-fun {variable.sexpr()} "
            f"() {variable.sort().sexpr()})"
            for variable in variables
        ]

        lines = [
            "(set-logic QF_LIA)",
            *declarations,
            f"(assert {expression.sexpr()})",
            "(check-sat)"
        ]

        return "\n".join(lines).strip()

    @staticmethod
    def compute_digest(
        payload: dict
    ) -> str:

        serialized = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True
        )

        return hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()
