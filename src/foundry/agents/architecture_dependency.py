from graphlib import TopologicalSorter

from foundry.schemas.architecture import ArchitectureSchema


class ArchitectureDependencyAnalyzer:

    @staticmethod
    def build_dependency_graph(
        architecture: ArchitectureSchema
    ) -> dict[str, set[str]]:
        return {
            module.name: set(module.dependencies)
            for module in architecture.modules
        }

    @classmethod
    def get_execution_layers(
        cls,
        architecture: ArchitectureSchema
    ) -> list[list[str]]:
        graph = cls.build_dependency_graph(architecture)

        sorter = TopologicalSorter(graph)
        sorter.prepare()

        layers: list[list[str]] = []

        while sorter.is_active():
            ready = sorted(sorter.get_ready())

            layers.append(ready)

            sorter.done(*ready)

        return layers

    @classmethod
    def get_execution_order(
        cls,
        architecture: ArchitectureSchema
    ) -> list[str]:
        return [
            module
            for layer in cls.get_execution_layers(architecture)
            for module in layer
        ]

    @classmethod
    def get_transitive_dependencies(
        cls,
        architecture: ArchitectureSchema,
        module_name: str
    ) -> set[str]:
        graph = cls.build_dependency_graph(architecture)

        if module_name not in graph:
            raise KeyError(f"Unknown module: {module_name}")

        visited: set[str] = set()
        stack = list(graph[module_name])

        while stack:
            dependency = stack.pop()

            if dependency in visited:
                continue

            visited.add(dependency)
            stack.extend(graph[dependency] - visited)

        return visited

    @classmethod
    def get_dependents(
        cls,
        architecture: ArchitectureSchema,
        module_name: str
    ) -> set[str]:
        graph = cls.build_dependency_graph(architecture)

        if module_name not in graph:
            raise KeyError(f"Unknown module: {module_name}")

        return {
            name
            for name, dependencies in graph.items()
            if module_name in dependencies
        }