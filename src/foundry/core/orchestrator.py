from foundry.agents.registry import AgentRegistry

from foundry.core.config import (
    OrchestratorConfig,
    OrchestratorConfigFactory
)

from foundry.core.executor import TaskExecutor
from foundry.core.router import AgentRouter

from foundry.graph.state import FoundryState
from foundry.graph.state_factory import FoundryStateFactory
from foundry.graph.state_manager import FoundryStateManager
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStatus, WorkflowStage

from foundry.schemas.requirements import RequirementInput
from foundry.schemas.agent_task import AgentTask, TaskStatus

from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.graph.architecture_synchronizer import (
    ArchitectureStateSynchronizer
)


from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.agents.formal_specifier_task_factory import (
    FormalSpecifierTaskFactory
)
from foundry.graph.formal_specification_synchronizer import (
    FormalSpecificationStateSynchronizer
)

from foundry.agents.architecture_dependency import (
    ArchitectureDependencyAnalyzer
)
from foundry.agents.coder_task_factory import CoderTaskFactory
from foundry.agents.dependency_context_resolver import (
    DependencyContextResolver
)
from foundry.agents.code_artifact_collector import (
    CodeArtifactCollector
)

from foundry.agents.verifier_task_factory import (
    VerifierTaskFactory
)

from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer
)

from foundry.graph.state_validator import FoundryStateValidator
from foundry.core.verification_failure_handler import (
    VerificationFailureHandler
)

from asyncio import to_thread

from foundry.agents.security_auditor_agent import SecurityAuditorAgent
from foundry.agents.security_auditor_task_factory import SecurityAuditorTaskFactory
from foundry.graph.security_audit_report_synchronizer import (
    SecurityAuditReportSynchronizer,
)
from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.agent_task import AgentRole
from foundry.schemas.security_audit_report import SecurityAuditReport



from foundry.core.repair_attempt_policy import RepairAttemptPolicy
from foundry.core.repair_context_aggregator import RepairContextAggregator
from foundry.core.repair_planner import RepairPlanner
from foundry.graph.security_audit_route import SecurityAuditRouter
from foundry.graph.verification_route import VerificationRouter
from foundry.schemas.repair_loop import RepairFeedback
from foundry.schemas.verification_property import VerificationPlan

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp.types import CallToolResult

    from foundry.mcp.client import FoundryMCPClient

class FoundryOrchestrator:

    def __init__(
        self,
        registry: AgentRegistry,
        config: OrchestratorConfig | None = None,
        *,
        mcp_client: "FoundryMCPClient | None" = None,
        repair_policy: RepairAttemptPolicy | None = None
    ):

        self.registry = registry
        self.repair_policy = repair_policy or RepairAttemptPolicy()

        self.config = (
            config or OrchestratorConfigFactory.create_default()
        )
        
        self.executor = TaskExecutor(registry, self.config)

        self.router = AgentRouter(registry)

        self.state_manager = FoundryStateManager()
        
        self._mcp_client = mcp_client
        
    _MCP_TOOLS = frozenset(
        {
            "read_file",
            "write_file",
            "git_head",
            "git_tracked_files",
            "z3_verify",
            "run_sandbox",
            "scan_security",
            "search_memory",
        }
    )    

    def initialize(
        self,
        requirement: RequirementInput
    ) -> FoundryState:

        state = FoundryStateFactory.create_initial_state(
            requirement
        )

        updates = {
            **self.state_manager.transition_status(
                state, WorkflowStatus.RUNNING
            ),
            **self.state_manager.transition_stage(
                state, WorkflowStage.ARCHITECTURE
            )
        }

        return StateTransaction.apply(state, updates)

    def submit_tasks(
        self,
        state: FoundryState,
        tasks: list[AgentTask]
    ) -> FoundryState:

        updates = {}

        for task in tasks:

            key = str(task.task_id)

            if key in state.get("tasks", {}) or key in updates:
                raise ValueError(f"Duplicate task: {key}")

            if task.status != TaskStatus.PENDING:
                raise ValueError("New task must be pending")

            self.router.route_task(task)

            updates[key] = task.model_copy(deep=True)

        return StateTransaction.apply(
            state,
            {"tasks": updates}
        )
        
    def propagate_blocked_tasks(
        self,
        state: FoundryState
    ) -> FoundryState:

        tasks = {
            key: task.model_copy(deep=True)
            for key, task in state.get("tasks", {}).items()
        }

        updates = {}

        changed = True

        while changed:

            changed = False

            for key, task in tasks.items():

                if task.status != TaskStatus.PENDING:
                    continue

                blocked = any(
                    tasks[str(dependency)].status in {
                        TaskStatus.FAILED,
                        TaskStatus.BLOCKED
                    }
                    for dependency in task.dependencies
                )

                if blocked:

                    task.status = TaskStatus.BLOCKED

                    updates[key] = task

                    changed = True

        return StateTransaction.apply(
            state,
            {"tasks": updates}
        )

    def fail_workflow(
        self,
        state: FoundryState,
        reason: str
    ) -> FoundryState:

        updates = {
            **self.state_manager.transition_status(
                state, WorkflowStatus.FAILED
            ),
            "errors": [reason]
        }

        return StateTransaction.apply(state, updates)

    @staticmethod
    def has_failed_tasks(state: FoundryState) -> bool:

        return any(
            task.status == TaskStatus.FAILED
            for task in state.get("tasks", {}).values()
        )

    @staticmethod
    def has_unfinished_tasks(state: FoundryState) -> bool:

        return any(
            task.status in {
                TaskStatus.PENDING,
                TaskStatus.RUNNING
            }
            for task in state.get("tasks", {}).values()
        )
        
    async def run_tasks(
        self,
        state: FoundryState
    ) -> FoundryState:

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow must be running")

        for _ in range(self.config.max_workflow_iterations):

            state = self.propagate_blocked_tasks(state)

            if self.config.fail_fast and self.has_failed_tasks(state):

                return self.fail_workflow(
                    state,
                    "Task execution failed"
                )

            if not self.has_unfinished_tasks(state):
                break

            scheduled = self.executor.scheduler.schedule(state)

            if not scheduled:

                return self.fail_workflow(
                    state,
                    "No executable tasks available"
                )

            state = await self.executor.execute_batch(state)

        state = self.propagate_blocked_tasks(state)

        if self.has_failed_tasks(state):

            return self.fail_workflow(
                state,
                "One or more tasks failed"
            )

        if any(
            task.status == TaskStatus.BLOCKED
            for task in state.get("tasks", {}).values()
        ):

            return self.fail_workflow(
                state,
                "Unresolved blocked tasks"
            )

        if self.has_unfinished_tasks(state):

            return self.fail_workflow(
                state,
                "Maximum workflow iterations exceeded"
            )

        return state 

    async def run_architecture(
        self,
        state: FoundryState
    ) -> FoundryState:

        if state["current_stage"] != WorkflowStage.ARCHITECTURE:
            raise ValueError("Invalid architecture stage")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow is not running")

        if state["architecture"] is not None or state["tasks"]:
            raise ValueError("Architecture execution already initialized")

        task = ArchitectTaskFactory.create(
            state["requirement"]
        )

        submitted = self.submit_tasks(state, [task])

        executed = await self.run_tasks(submitted)

        if executed["workflow_status"] == WorkflowStatus.FAILED:
            return executed

        synchronized = ArchitectureStateSynchronizer.synchronize(
            executed,
            task.task_id
        )

        updates = self.state_manager.transition_stage(
            synchronized,
            WorkflowStage.FORMAL_SPECIFICATION
        )

        return StateTransaction.apply(synchronized, updates)   

    async def run_formal_specification(
        self,
        state: FoundryState
    ) -> FoundryState:

        if state["current_stage"] != WorkflowStage.FORMAL_SPECIFICATION:
            raise ValueError("Invalid formal specification stage")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow is not running")

        if state["architecture"] is None:
            raise ValueError("Architecture is missing")

        if state["formal_specification"] is not None:
            raise ValueError("Formal specification already exists")

        if any(
            task.assigned_to == AgentRole.FORMAL_SPECIFIER
            for task in state["tasks"].values()
        ):
            raise ValueError("Formal specifier task already exists")

        if self.has_unfinished_tasks(state):
            raise ValueError("Existing unfinished tasks")

        architect_tasks = [
            task
            for task in state["tasks"].values()
            if (
                task.assigned_to == AgentRole.ARCHITECT
                and task.status == TaskStatus.COMPLETED
            )
        ]

        if len(architect_tasks) != 1:
            raise ValueError("Expected exactly one completed architect task")

        task = FormalSpecifierTaskFactory.create(
            requirement=state["requirement"],
            architecture=state["architecture"],
            architect_task=architect_tasks[0]
        )

        submitted = self.submit_tasks(state, [task])

        executed = await self.run_tasks(submitted)

        if executed["workflow_status"] == WorkflowStatus.FAILED:
            return executed

        synchronized = FormalSpecificationStateSynchronizer.synchronize(
            executed,
            task.task_id
        )

        updates = self.state_manager.transition_stage(
            synchronized,
            WorkflowStage.CODING
        )

        return StateTransaction.apply(synchronized, updates)    
    
    async def run_coding(
        self,
        state: FoundryState
    ) -> FoundryState:

        if state["current_stage"] != WorkflowStage.CODING:
            raise ValueError("Invalid coding stage")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow is not running")

        architecture = state["architecture"]
        specification = state["formal_specification"]

        if architecture is None:
            raise ValueError("Architecture is missing")

        if specification is None:
            raise ValueError("Formal specification is missing")

        unfinished = [
            task for task in state["tasks"].values()
            if task.status in (TaskStatus.PENDING, TaskStatus.RUNNING)
        ]
        if len(unfinished) == 1:
            task = unfinished[0]
            if (
                task.status == TaskStatus.PENDING
                and task.assigned_to == AgentRole.CODER
                and "repair_context" in task.input_data
            ):
                current = await self.run_tasks(state)
                if current["workflow_status"] == WorkflowStatus.FAILED:
                    return current
                try:
                    CodeArtifactCollector.build(current)
                except (ValueError, TypeError, KeyError) as exc:
                    return self.fail_workflow(current, f"Repair validation failed: {exc}")
                return StateTransaction.apply(
                    current, self.state_manager.transition_stage(current, WorkflowStage.VERIFICATION)
                )

        if unfinished:
            raise ValueError("Existing unfinished tasks")

        if any(
            task.assigned_to == AgentRole.CODER
            for task in state["tasks"].values()
        ):
            raise ValueError("Coding execution already initialized")

        specifier_tasks = [
            task
            for task in state["tasks"].values()
            if (
                task.assigned_to == AgentRole.FORMAL_SPECIFIER
                and task.status == TaskStatus.COMPLETED
            )
        ]

        if len(specifier_tasks) != 1:
            raise ValueError(
                "Expected exactly one completed formal specifier task"
            )

        specifier_task = specifier_tasks[0]

        layers = ArchitectureDependencyAnalyzer.get_execution_layers(
            architecture
        )

        current = state

        for layer in layers:

            tasks = []

            for module_name in layer:

                dependency_artifacts = DependencyContextResolver.resolve(
                    current,
                    module_name
                )

                task = CoderTaskFactory.create(
                    requirement=current["requirement"],
                    architecture=architecture,
                    specification=specification,
                    formal_specifier_task=specifier_task,
                    module_name=module_name,
                    dependency_artifacts=dependency_artifacts
                )

                tasks.append(task)

            submitted = self.submit_tasks(current, tasks)

            current = await self.run_tasks(submitted)

            if current["workflow_status"] == WorkflowStatus.FAILED:
                return current

        try:
            CodeArtifactCollector.build(current)

        except (ValueError, KeyError) as error:
            return self.fail_workflow(
                current,
                f"Code artifact assembly failed: {error}"
            )

        updates = self.state_manager.transition_stage(
            current,
            WorkflowStage.VERIFICATION
        )

        return StateTransaction.apply(current, updates)
    
    async def run_verification(
        self,
        state: FoundryState
    ) -> FoundryState:

        FoundryStateValidator.validate(state)

        verifier_task = VerifierTaskFactory.create(
            state
        )

        current = self.submit_tasks(
            state,
            [verifier_task]
        )

        current = await self.run_tasks(
            current
        )

        if (
            current["workflow_status"]
            == WorkflowStatus.FAILED
        ):
            return current

        try:

            current = (
                VerificationReportStateSynchronizer.synchronize(
                    current,
                    verifier_task.task_id
                )
            )

        except Exception as exc:

            return self.fail_workflow(
                current,
                (
                    "Verification report synchronization "
                    f"failed: {exc}"
                )
            )

        report = next(
            report
            for report in current[
                "verification_reports"
            ].values()
            if report.task_id == verifier_task.task_id
        )

        route = VerificationRouter.select(report)
        if route == "repair":
            try:
                result = VerificationReportStateSynchronizer.resolve_result(current, verifier_task.task_id)
                plan = VerificationPlan.model_validate(result.output_data["verification_plan"])
                feedback = RepairContextAggregator.collect(verification=(report, plan))
            except (ValueError, KeyError, TypeError) as exc:
                return self.fail_workflow(current, f"Invalid verification feedback: {exc}")
            return self.queue_repair(current, feedback)
        if route == "failed":

            return self.fail_workflow(
                current,
                VerificationFailureHandler.build_reason(
                report
                )
            )
   

        updates = self.state_manager.transition_stage(
            current,
            WorkflowStage.SECURITY_AUDIT
        )

        return StateTransaction.apply(
            current,
            updates
        )
    async def run_security_audit(self, state: FoundryState) -> FoundryState:
        task = SecurityAuditorTaskFactory.create(state)

        if not self.registry.contains(AgentRole.SECURITY_AUDITOR):
            self.registry.register(SecurityAuditorAgent())

        auditor = self.router.route_task(task)
        if not isinstance(auditor, SecurityAuditorAgent):
            raise TypeError("Expected SecurityAuditorAgent for the security audit.")

        submitted = self.submit_tasks(state, [task])
        executed = await self.run_tasks(submitted)

        if executed["workflow_status"] == WorkflowStatus.FAILED:
            return executed

        try:
            audited = await to_thread(
                SecurityAuditReportSynchronizer.synchronize,
                executed,
                task.task_id,
                auditor.engine,
            )

            result, = (
                item
                for item in audited["agent_results"].values()
                if item.task_id == task.task_id
                and item.agent == AgentRole.SECURITY_AUDITOR
                and item.status == AgentResultStatus.SUCCESS
            )

            report = SecurityAuditReport.model_validate(
                result.output_data["security_audit_report"]
            )

        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            return self.fail_workflow(
                executed,
                f"Security audit report validation failed ({type(exc).__name__}).",
            )

        if SecurityAuditRouter.select(report) == "repair":
            feedback = RepairContextAggregator.collect(security_report=report)
            return self.queue_repair(audited, feedback)

        return StateTransaction.apply_batch(
            audited,
            [
                self.state_manager.transition_stage(
                    audited,
                    WorkflowStage.HUMAN_REVIEW,
                ),
                self.state_manager.transition_status(
                    audited,
                    WorkflowStatus.WAITING_FOR_APPROVAL,
                ),
            ],
        )

    def queue_repair(self, state: FoundryState, feedback: list[RepairFeedback]) -> FoundryState:
        try:
            task = RepairPlanner.create(state, feedback, self.repair_policy)
            submitted = self.submit_tasks(state, [task])
            return StateTransaction.apply(
                submitted, self.state_manager.transition_stage(submitted, WorkflowStage.CODING)
            )
        except (ValueError, TypeError, KeyError) as exc:
            return self.fail_workflow(state, f"Cannot schedule repair: {exc}")
        
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> "CallToolResult":
        if name not in self._MCP_TOOLS:
            raise ValueError(f"Unknown Foundry MCP tool: {name}")

        if self._mcp_client is None:
            raise RuntimeError("FoundryOrchestrator requires a connected MCP client.")

        return await self._mcp_client.call_tool(name, arguments)    
