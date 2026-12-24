from collections.abc import Sequence
from uuid import UUID

from docker import DockerClient

from foundry.core.docker_sandbox_lifecycle import DockerSandboxLifecycle
from foundry.core.sandbox_config import SandboxConfig
from foundry.core.sandbox_integrity import SandboxArtifactIntegrity
from foundry.core.sandbox_workspace import SandboxWorkspaceBuilder
from foundry.sandbox.check_adapter import SandboxCheck, SandboxCheckAdapter
from foundry.sandbox.execution_monitor import SandboxExecutionMonitor
from foundry.sandbox.pytest_adapter import PytestSandboxAdapter
from foundry.sandbox.report_builder import SandboxReportBuilder
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionRequest,
    SandboxExecutionResult,
    SandboxReportCheck,
)


class SandboxExecutionService:
    _CHECKS: tuple[SandboxCheck, ...] = ("compile", "ruff", "mypy")

    def __init__(self, client: DockerClient, config: SandboxConfig) -> None:
        lifecycle = DockerSandboxLifecycle(client, config)
        self._checks = SandboxCheckAdapter(lifecycle)
        self._pytest = PytestSandboxAdapter(lifecycle)
        self._monitor = SandboxExecutionMonitor(config.limits)

    def run(
        self,
        request: SandboxExecutionRequest,
        *,
        expected_task_id: UUID,
        expected_artifacts: Sequence[ModuleCodeArtifact],
    ) -> SandboxExecutionReport:
        snapshot = request.model_copy(deep=True)

        SandboxArtifactIntegrity.validate(
            snapshot,
            expected_task_id=expected_task_id,
            expected_artifacts=expected_artifacts,
        )

        results: dict[SandboxReportCheck, SandboxExecutionResult] = {}

        with SandboxWorkspaceBuilder.create(snapshot) as workspace:
            for check in self._CHECKS:
                results[check] = self._monitor.execute(
                    snapshot.task_id,
                    self._checks.start(check, workspace),
                )

            results["pytest"] = self._monitor.execute(
                snapshot.task_id,
                self._pytest.start(workspace),
            )

        return SandboxReportBuilder.build(snapshot.task_id, results)