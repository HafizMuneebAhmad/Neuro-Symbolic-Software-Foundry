
from pydantic import Field, model_validator

from .base import FoundryBaseModel


class ModuleSpec(FoundryBaseModel):

    name: str = Field(min_length=2)

    purpose: str = Field(min_length=10)

    files: list[str] = Field(min_length=1)

    dependencies: list[str] = Field(default_factory=list)

    public_interfaces: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_module(self):

        if len(self.files) != len(set(self.files)):
            raise ValueError("Duplicate files in module")

        if len(self.dependencies) != len(set(self.dependencies)):
            raise ValueError("Duplicate dependencies")

        if self.name in self.dependencies:
            raise ValueError("Module cannot depend on itself")

        return self



class ArchitectureSchema(FoundryBaseModel):

    project_name: str = Field(min_length=3)

    project_description: str = Field(min_length=20)

    modules: list[ModuleSpec] = Field(min_length=1)

    entrypoints: list[str] = Field(min_length=1)

    architecture_decisions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_architecture(self):

        module_names = [module.name for module in self.modules]

        if len(module_names) != len(set(module_names)):
            raise ValueError("Duplicate module names")

        known_modules = set(module_names)

        # Validate dependency references
        for module in self.modules:

            for dependency in module.dependencies:

                if dependency not in known_modules:
                    raise ValueError(
                        f"Unknown dependency: {dependency}"
                    )

        # Validate entrypoints
        for entrypoint in self.entrypoints:

            if entrypoint not in known_modules:
                raise ValueError(
                    f"Unknown entrypoint: {entrypoint}"
                )

        # Detect circular dependencies
        graph = {
            module.name: module.dependencies
            for module in self.modules
        }

        visited = set()
        active = set()

        def has_cycle(node):

            if node in active:
                return True

            if node in visited:
                return False

            active.add(node)

            for dependency in graph[node]:

                if has_cycle(dependency):
                    return True

            active.remove(node)
            visited.add(node)

            return False

        for module_name in graph:

            if has_cycle(module_name):
                raise ValueError(
                    "Circular module dependency detected"
                )

        return self
