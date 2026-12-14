from pydantic import Field, model_validator

from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.agent_task import AgentRole


class ExecutionPolicy(FoundryBaseModel):

    max_retries: int = Field(default=3, ge=0, le=10)

    timeout_seconds: float = Field(default=120, gt=0)

    retry_delay_seconds: float = Field(default=2, ge=0)

    backoff_multiplier: float = Field(default=2, ge=1)

    max_retry_delay_seconds: float = Field(default=60, gt=0)

    @model_validator(mode="after")
    def validate_policy(self):

        if self.retry_delay_seconds > self.max_retry_delay_seconds:
            raise ValueError(
                "Initial retry delay exceeds maximum retry delay"
            )

        return self

    def calculate_retry_delay(self, attempt: int) -> float:

        if attempt < 1:
            raise ValueError("Attempt must be greater than zero")

        delay = (
            self.retry_delay_seconds
            * self.backoff_multiplier ** (attempt - 1)
        )

        return min(delay, self.max_retry_delay_seconds)
    
class OrchestratorConfig(FoundryBaseModel):

    max_concurrent_agents: int = Field(
        default=3, ge=1, le=20
    )

    max_workflow_iterations: int = Field(
        default=30, ge=1
    )

    max_verification_retries: int = Field(
        default=3, ge=0
    )

    require_human_approval: bool = True

    fail_fast: bool = True

    default_policy: ExecutionPolicy = Field(
        default_factory=ExecutionPolicy
    )

    agent_policies: dict[AgentRole, ExecutionPolicy] = Field(
        default_factory=dict
    )

    def get_agent_policy(
        self,
        role: AgentRole
    ) -> ExecutionPolicy:

        policy = self.agent_policies.get(
            role,
            self.default_policy
        )

        return policy.model_copy(deep=True)
class OrchestratorConfigFactory:

    @staticmethod
    def create_default() -> OrchestratorConfig:

        return OrchestratorConfig(

            max_concurrent_agents=3,

            max_workflow_iterations=30,

            agent_policies={

                AgentRole.ARCHITECT: ExecutionPolicy(
                    max_retries=2,
                    timeout_seconds=120
                ),

                AgentRole.FORMAL_SPECIFIER: ExecutionPolicy(
                    max_retries=3,
                    timeout_seconds=180
                ),

                AgentRole.CODER: ExecutionPolicy(
                    max_retries=3,
                    timeout_seconds=300
                ),

                AgentRole.VERIFIER: ExecutionPolicy(
                    max_retries=2,
                    timeout_seconds=180
                ),

                AgentRole.SECURITY_AUDITOR: ExecutionPolicy(
                    max_retries=2,
                    timeout_seconds=120
                )
            }
        )        
    