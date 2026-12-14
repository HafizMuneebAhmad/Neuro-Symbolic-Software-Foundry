from foundry.agents.base_agent import BaseAgent
from foundry.schemas.agent_task import AgentRole


class AgentRegistry:

    def __init__(self):

        self._agents: dict[AgentRole, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:

        if not isinstance(agent, BaseAgent):
            raise TypeError("Agent must inherit BaseAgent")

        role = AgentRole(agent.role)

        if role in self._agents:
            raise ValueError(f"Agent already registered: {role.value}")

        self._agents[role] = agent

    def unregister(self, role: AgentRole) -> None:

        if role not in self._agents:
            raise KeyError(f"Agent not registered: {role}")

        del self._agents[role]

    def get(self, role: AgentRole) -> BaseAgent:

        if role not in self._agents:
            raise KeyError(f"Agent not registered: {role}")

        return self._agents[role]

    def contains(self, role: AgentRole) -> bool:

        return role in self._agents

    def registered_roles(self) -> list[AgentRole]:

        return list(self._agents.keys())

    def validate_required_agents(
        self,
        required_roles: set[AgentRole]
    ) -> None:

        missing = required_roles - self._agents.keys()

        if missing:
            raise ValueError(
                f"Missing required agents: "
                f"{', '.join(sorted(role.value for role in missing))}"
            )

    def __len__(self) -> int:

        return len(self._agents)
    