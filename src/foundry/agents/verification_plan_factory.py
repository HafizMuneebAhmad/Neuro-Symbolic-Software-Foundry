import ast

from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.python_ast_validator import PythonASTValidator
from foundry.agents.symbolic_translator import SymbolicTranslator

from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.code_artifact import ModuleCodeArtifact

from foundry.schemas.formal_specification import (
    FormalSpecification,
    ConstraintType
)

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty,
    VerificationPlan
)


class VerificationPlanFactory:

    @classmethod
    def create(
        cls,
        architecture: ArchitectureSchema,
        specification: FormalSpecification,
        artifacts: list[ModuleCodeArtifact]
    ) -> VerificationPlan:

        target = cls.resolve_target(
            architecture,
            artifacts
        )

        preconditions = [
            constraint.constraint_id
            for constraint in specification.constraints
            if constraint.constraint_type
            == ConstraintType.PRECONDITION
        ]

        properties = [
            VerificationProperty(
                target=target.model_copy(deep=True),
                constraint_id=constraint.constraint_id,
                precondition_ids=list(preconditions)
            )
            for constraint in specification.constraints
            if constraint.constraint_type
            == ConstraintType.POSTCONDITION
        ]

        plan = VerificationPlan(
            specification_id=specification.specification_id,
            properties=properties
        )

        plan.validate_against(specification)

        return plan

    @staticmethod
    def resolve_target(
        architecture: ArchitectureSchema,
        artifacts: list[ModuleCodeArtifact]
    ) -> VerificationTarget:

        # Unscoped specifications can be bound automatically
        # only when a single public function is unambiguous.

        interfaces = [
            (module.name, interface)
            for module in architecture.modules
            for interface in module.public_interfaces
        ]

        if len(interfaces) != 1:
            raise ValueError(
                "Ambiguous verification target. "
                "An explicit verification plan is required."
            )

        module_name, public_interface = interfaces[0]
        declared = PythonASTValidator.parse_declared_signature(
            public_interface
        )

        if declared is None:
            function_name = public_interface
            expected_signature = None
        else:
            name_parts, expected_signature = declared

            if len(name_parts) != 1:
                raise ValueError(
                    "Verification target must be a top-level function."
                )

            function_name = name_parts[0]

        translator = SymbolicTranslator()

        candidates = []

        for artifact in artifacts:

            if artifact.module_name != module_name:
                continue

            for generated_file in artifact.files:

                path = CodeFileValidator.normalize_path(
                    generated_file.file_path
                )

                if not path.endswith(".py"):
                    continue

                tree = translator.parse_source(
                    generated_file.content
                )

                for node in tree.body:

                    if (
                        isinstance(node, ast.FunctionDef)
                        and node.name == function_name
                    ):
                        candidates.append((path, node))

        if len(candidates) != 1:
            raise ValueError(
                "Exactly one top-level function "
                "must match the verification target."
            )

        path, function = candidates[0]

        if (
            expected_signature is not None
            and not PythonASTValidator.signatures_match(
                expected_signature,
                function
            )
        ):
            raise ValueError(
                "Verification target signature does not match its public interface."
            )

        return VerificationTarget(
            module_name=module_name,
            file_path=path,
            function_name=function_name,
            parameters=translator.validate_signature(function)
        )
