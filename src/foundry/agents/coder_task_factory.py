from foundry.schemas.agent_task import AgentTask, AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.code_artifact import ModuleCodeArtifact


class CoderTaskFactory:

    @staticmethod
    def create(
        requirement: RequirementInput,
        architecture: ArchitectureSchema,
        specification: FormalSpecification,
        formal_specifier_task: AgentTask,
        module_name: str,
        dependency_artifacts: list[ModuleCodeArtifact]
    ) -> AgentTask:

        if formal_specifier_task.assigned_to != AgentRole.FORMAL_SPECIFIER:
            raise ValueError("Invalid formal specifier task")

        if formal_specifier_task.status != TaskStatus.COMPLETED:
            raise ValueError("Formal specifier task is not completed")

        if specification.task_id != formal_specifier_task.task_id:
            raise ValueError("Specification task ID mismatch")

        if RequirementInput.model_validate(
            formal_specifier_task.input_data["requirement"]
        ) != requirement:
            raise ValueError("Requirement mismatch")

        if ArchitectureSchema.model_validate(
            formal_specifier_task.input_data["architecture"]
        ) != architecture:
            raise ValueError("Architecture mismatch")

        module = next(
            (
                module for module in architecture.modules
                if module.name == module_name
            ),
            None
        )

        if module is None:
            raise ValueError(f"Unknown module: {module_name}")

        artifacts = {
            artifact.module_name: artifact
            for artifact in dependency_artifacts
        }

        if len(artifacts) != len(dependency_artifacts):
            raise ValueError("Duplicate dependency artifacts")

        if set(artifacts) != set(module.dependencies):
            raise ValueError("Dependency artifacts mismatch")

        ordered_artifacts = [
            artifacts[name]
            for name in module.dependencies
        ]

        return AgentTask(
            assigned_to=AgentRole.CODER,
            description=f"Implement the {module_name} software module.",
            dependencies=[
                formal_specifier_task.task_id,
                *[
                    artifact.task_id
                    for artifact in ordered_artifacts
                ]
            ],
            input_data={
                "requirement": requirement.model_dump(mode="json"),
                "architecture": architecture.model_dump(mode="json"),
                "formal_specification": specification.model_dump(mode="json"),
                "module_name": module_name,
                "dependency_artifacts": [
                    artifact.model_dump(mode="json")
                    for artifact in ordered_artifacts
                ]
            }
        )