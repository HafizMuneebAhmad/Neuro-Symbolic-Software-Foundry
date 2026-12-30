from enum import Enum


class WorkflowStage(str, Enum):
    INITIALIZATION = "initialization"
    ARCHITECTURE = "architecture"
    FORMAL_SPECIFICATION = "formal_specification"
    CODING = "coding"
    VERIFICATION = "verification"
    SECURITY_AUDIT = "security_audit"
    HUMAN_REVIEW = "human_review"
    COMPLETED = "completed"


class WorkflowStatus(str, Enum):
    INITIALIZED = "initialized"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    FAILED = "failed"
    COMPLETED = "completed"
    
class StateTransitionManager:

    STAGE_TRANSITIONS = {

        WorkflowStage.INITIALIZATION: {
            WorkflowStage.ARCHITECTURE
        },

        WorkflowStage.ARCHITECTURE: {
            WorkflowStage.FORMAL_SPECIFICATION
        },

        WorkflowStage.FORMAL_SPECIFICATION: {
            WorkflowStage.CODING
        },

        WorkflowStage.CODING: {
            WorkflowStage.VERIFICATION
        },

        WorkflowStage.VERIFICATION: {
            WorkflowStage.CODING,
            WorkflowStage.SECURITY_AUDIT
        },

        WorkflowStage.SECURITY_AUDIT: {
            WorkflowStage.CODING,
            WorkflowStage.HUMAN_REVIEW
        },

        WorkflowStage.HUMAN_REVIEW: {
            WorkflowStage.CODING,
            WorkflowStage.COMPLETED
        },

        WorkflowStage.COMPLETED: set()
    }

    @classmethod
    def validate_stage_transition(
        cls,
        current: WorkflowStage,
        target: WorkflowStage
    ) -> bool:

        allowed = cls.STAGE_TRANSITIONS.get(current, set())

        if target not in allowed:
            raise ValueError(
                f"Invalid transition: {current.value} -> {target.value}"
            )

        return True

    @staticmethod
    def validate_status_transition(
        current: WorkflowStatus,
        target: WorkflowStatus
    ) -> bool:

        allowed = {

            WorkflowStatus.INITIALIZED: {
                WorkflowStatus.RUNNING,
                WorkflowStatus.FAILED
            },

            WorkflowStatus.RUNNING: {
                WorkflowStatus.WAITING_FOR_APPROVAL,
                WorkflowStatus.FAILED,
                WorkflowStatus.COMPLETED
            },

            WorkflowStatus.WAITING_FOR_APPROVAL: {
                WorkflowStatus.RUNNING,
                WorkflowStatus.FAILED
            },

            WorkflowStatus.FAILED: set(),

            WorkflowStatus.COMPLETED: set()
        }

        if target not in allowed[current]:
            raise ValueError(
                f"Invalid status transition: "
                f"{current.value} -> {target.value}"
            )

        return True    
