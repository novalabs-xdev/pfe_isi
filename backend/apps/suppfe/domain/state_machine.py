from decimal import Decimal

from .enums import ProjectStatus


class DomainRuleViolation(ValueError):
    """Exception levée lorsqu'une règle métier du domaine est violée."""


ALLOWED_PROJECT_TRANSITIONS: dict[str, set[str]] = {
    ProjectStatus.EN_COURS: {ProjectStatus.VALIDABLE_SOUTENANCE},
    ProjectStatus.VALIDABLE_SOUTENANCE: {ProjectStatus.SOUTENANCE_PLANIFIEE},
    ProjectStatus.SOUTENANCE_PLANIFIEE: {ProjectStatus.EVALUE},
    ProjectStatus.EVALUE: {ProjectStatus.CLOS},
    ProjectStatus.CLOS: set(),
}


def get_allowed_transitions(current: str) -> list[str]:
    return sorted(ALLOWED_PROJECT_TRANSITIONS.get(current, set()))


def can_transition_project_status(current: str, target: str) -> bool:
    return target in ALLOWED_PROJECT_TRANSITIONS.get(current, set())


def assert_project_transition(current: str, target: str) -> None:
    if not can_transition_project_status(current, target):
        raise DomainRuleViolation(
            f"Transition d'état interdite pour le projet : {current} -> {target}."
        )


def validate_evaluation_score(score: Decimal) -> Decimal:
    if not isinstance(score, Decimal) or not score.is_finite():
        raise DomainRuleViolation("La note doit être un nombre décimal fini valide.")
    if score < Decimal("0.00") or score > Decimal("20.00"):
        raise DomainRuleViolation("La note doit être comprise entre 0.00 et 20.00 inclus.")
    return score
