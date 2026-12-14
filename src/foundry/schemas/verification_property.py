import keyword
from uuid import UUID, uuid4

from pydantic import Field, field_validator, model_validator

from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.formal_specification import (
    ConstraintType,
    FormalSpecification
)


class VerificationTarget(FoundryBaseModel):
    module_name: str = Field(min_length=2)
    file_path: str = Field(min_length=1)
    function_name: str = Field(min_length=1)
    parameters: list[str]

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:
        parts = value.split("/")

        if (
            "\\" in value
            or ":" in value
            or "\x00" in value
            or any(part in {"", ".", ".."} for part in parts)
            or not value.endswith(".py")
        ):
            raise ValueError("Invalid Python source path.")

        return value

    @field_validator("function_name")
    @classmethod
    def validate_function_name(cls, value: str) -> str:
        if not value.isidentifier() or keyword.iskeyword(value):
            raise ValueError("Invalid function name.")

        return value

    @field_validator("parameters")
    @classmethod
    def validate_parameters(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Duplicate function parameters.")

        for value in values:
            if (
                not value.isidentifier()
                or keyword.iskeyword(value)
                or value == "result"
            ):
                raise ValueError(
                    f"Invalid or reserved parameter: {value}"
                )

        return values

    def identity(self) -> tuple[str, str, str]:
        return (
            self.module_name,
            self.file_path,
            self.function_name
        )


class VerificationProperty(FoundryBaseModel):
    property_id: UUID = Field(default_factory=uuid4)
    target: VerificationTarget
    constraint_id: str = Field(min_length=3)
    precondition_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_property(self) -> "VerificationProperty":
        if len(self.precondition_ids) != len(
            set(self.precondition_ids)
        ):
            raise ValueError("Duplicate precondition IDs.")

        if any(
            len(item.strip()) < 3
            for item in self.precondition_ids
        ):
            raise ValueError("Invalid precondition ID.")

        if self.constraint_id in self.precondition_ids:
            raise ValueError(
                "Property cannot reference itself as a precondition."
            )

        return self


class VerificationPlan(FoundryBaseModel):
    plan_id: UUID = Field(default_factory=uuid4)
    specification_id: UUID
    properties: list[VerificationProperty] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_plan(self) -> "VerificationPlan":
        property_ids = set()
        target_constraints = set()
        target_configurations = {}

        for prop in self.properties:
            if prop.property_id in property_ids:
                raise ValueError("Duplicate property ID.")

            property_ids.add(prop.property_id)

            target_key = prop.target.identity()
            constraint_key = (
                target_key,
                prop.constraint_id
            )

            if constraint_key in target_constraints:
                raise ValueError("Duplicate target constraint.")

            target_constraints.add(constraint_key)

            configuration = (
                tuple(prop.target.parameters),
                frozenset(prop.precondition_ids)
            )

            if target_key in target_configurations:
                if target_configurations[target_key] != configuration:
                    raise ValueError(
                        "Inconsistent verification target configuration."
                    )

            target_configurations[target_key] = configuration

        return self

    def validate_against(
        self,
        specification: FormalSpecification
    ) -> None:

        if self.specification_id != specification.specification_id:
            raise ValueError("Specification identity mismatch.")

        constraints = {
            item.constraint_id: item
            for item in specification.constraints
        }

        # Initial symbolic scope: preconditions and postconditions.
        # Unsupported constraints must not be silently ignored.

        supported_types = {
            ConstraintType.PRECONDITION,
            ConstraintType.POSTCONDITION
        }

        for constraint in constraints.values():
            if constraint.constraint_type not in supported_types:
                raise ValueError(
                    f"Unsupported constraint: {constraint.constraint_id}"
                )

        covered_postconditions = set()
        covered_preconditions = set()

        for prop in self.properties:
            constraint = constraints.get(prop.constraint_id)

            if constraint is None:
                raise ValueError(
                    f"Unknown constraint: {prop.constraint_id}"
                )

            if constraint.constraint_type != ConstraintType.POSTCONDITION:
                raise ValueError(
                    "Verification property must reference a postcondition."
                )

            parameters = set(prop.target.parameters)
            allowed_variables = parameters | {"result"}

            if not set(constraint.variables).issubset(
                allowed_variables
            ):
                raise ValueError(
                    "Unbound postcondition variables."
                )

            covered_postconditions.add(
                constraint.constraint_id
            )

            for precondition_id in prop.precondition_ids:
                precondition = constraints.get(precondition_id)

                if precondition is None:
                    raise ValueError(
                        f"Unknown precondition: {precondition_id}"
                    )

                if (
                    precondition.constraint_type
                    != ConstraintType.PRECONDITION
                ):
                    raise ValueError(
                        f"Invalid precondition: {precondition_id}"
                    )

                if not set(precondition.variables).issubset(
                    parameters
                ):
                    raise ValueError(
                        "Unbound precondition variables."
                    )

                covered_preconditions.add(precondition_id)

        expected_postconditions = {
            item.constraint_id
            for item in constraints.values()
            if item.constraint_type == ConstraintType.POSTCONDITION
        }

        expected_preconditions = {
            item.constraint_id
            for item in constraints.values()
            if item.constraint_type == ConstraintType.PRECONDITION
        }

        if covered_postconditions != expected_postconditions:
            raise ValueError("Incomplete postcondition coverage.")

        if covered_preconditions != expected_preconditions:
            raise ValueError("Incomplete precondition coverage.")
