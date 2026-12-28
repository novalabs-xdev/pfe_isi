from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentContext:
    """Contexte partagé lors de l'exécution d'un agent."""

    payload: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    """Résultat structuré retourné par un agent."""

    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


class BaseAgent(ABC):
    """Classe de base pour tous les agents métiers."""

    name: str = "base_agent"
    role: str = "generic"

    @abstractmethod
    def execute(self, context: AgentContext) -> AgentResult:
        """Exécute la tâche de l'agent à partir du contexte fourni."""
        raise NotImplementedError
