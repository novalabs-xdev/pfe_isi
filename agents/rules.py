from dataclasses import dataclass
from typing import Callable

from .base import AgentContext


@dataclass(frozen=True)
class BusinessRule:
    """Représente une règle métier vérifiable par le moteur de règles."""

    rule_id: str
    description: str
    validator: Callable[[AgentContext], bool]
    error_message: str


class RuleEngine:
    """Moteur d'évaluation des règles métiers avant/après exécution des agents."""

    def __init__(self, rules: list[BusinessRule] | None = None) -> None:
        self._rules: list[BusinessRule] = list(rules or [])

    def register(self, rule: BusinessRule) -> None:
        self._rules.append(rule)

    def validate(self, context: AgentContext) -> list[str]:
        """Retourne la liste des violations de règles métiers (vide si tout est valide)."""
        violations: list[str] = []
        for rule in self._rules:
            if not rule.validator(context):
                violations.append(f"[{rule.rule_id}] {rule.error_message}")
        return violations
