from .base import AgentContext, AgentResult, BaseAgent
from .rules import RuleEngine


class AgentOrchestrator:
    """Orchestrateur chargé d'exécuter les agents sous contrôle des règles métiers."""

    def __init__(self, rule_engine: RuleEngine | None = None) -> None:
        self.rule_engine = rule_engine or RuleEngine()
        self._agents: dict[str, BaseAgent] = {}

    def register_agent(self, agent: BaseAgent) -> None:
        self._agents[agent.name] = agent

    def run(self, agent_name: str, context: AgentContext) -> AgentResult:
        if agent_name not in self._agents:
            return AgentResult(
                success=False,
                errors=[f"Agent inconnu : '{agent_name}'"],
            )

        violations = self.rule_engine.validate(context)
        if violations:
            return AgentResult(success=False, errors=violations)

        return self._agents[agent_name].execute(context)
