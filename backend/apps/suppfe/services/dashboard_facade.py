from typing import Any

from django.db.models import Q

from apps.suppfe.domain.enums import SupervisionRequestStatus, TopicStatus, UserRole
from apps.suppfe.persistence.models import (
    Defense,
    Project,
    SupervisionRequest,
    Topic,
    User,
)
from apps.suppfe.services.use_cases import user_is_admin


class DashboardFacade:
    """Facade agrégeant en un seul appel toutes les données du tableau de bord selon le rôle (RBAC)."""

    @staticmethod
    def build_for_user(user: User) -> dict[str, Any]:
        is_admin = user_is_admin(user)
        is_staff = user.role == UserRole.STAFF

        # Projets filtrés par RBAC
        projects_qs = Project.objects.select_related("topic", "advisor").prefetch_related(
            "members__student"
        )
        if not is_admin:
            if is_staff:
                projects_qs = projects_qs.filter(
                    Q(advisor=user) | Q(defense__jury_members__juror=user)
                ).distinct()
            else:
                projects_qs = projects_qs.filter(members__student=user).distinct()

        # Sujets : Admin & Enseignants voient tous les sujets (évite les doublons), Étudiants voient les PUBLISHED
        topics_qs = Topic.objects.select_related("author")
        if not (is_admin or is_staff):
            topics_qs = topics_qs.filter(status=TopicStatus.PUBLISHED)

        # Demandes d'encadrement filtrées par RBAC
        requests_qs = SupervisionRequest.objects.select_related("project", "advisor")
        if not is_admin:
            if is_staff:
                requests_qs = requests_qs.filter(advisor=user)
            else:
                requests_qs = requests_qs.filter(project__members__student=user).distinct()

        # Soutenances filtrées par RBAC
        defenses_qs = Defense.objects.select_related("project").prefetch_related(
            "jury_members__juror", "evaluations__juror"
        )
        if not is_admin:
            if is_staff:
                defenses_qs = defenses_qs.filter(
                    Q(project__advisor=user) | Q(jury_members__juror=user)
                ).distinct()
            else:
                defenses_qs = defenses_qs.filter(project__members__student=user).distinct()

        # Enseignants et Étudiants (uniquement Admin et Staff)
        staff_qs = (
            User.objects.filter(role=UserRole.STAFF, is_active=True)
            .select_related("staff_profile")
            .prefetch_related("supervised_projects")
            .order_by("full_name")
            if (is_admin or is_staff)
            else User.objects.none()
        )
        students_qs = (
            User.objects.filter(role=UserRole.STUDENT, is_active=True)
            .select_related("student_profile")
            .order_by("full_name")
            if (is_admin or is_staff)
            else User.objects.none()
        )

        projects = list(projects_qs)
        topics = list(topics_qs)
        requests = list(requests_qs)
        defenses = list(defenses_qs)
        staff = list(staff_qs)
        students = list(students_qs)

        return {
            "user": user,
            "kpis": {
                "projects": len(projects),
                "topics": len(topics),
                "pending_requests": sum(
                    1 for r in requests if r.status == SupervisionRequestStatus.PENDING
                ),
                "defenses": len(defenses),
            },
            "projects": projects,
            "topics": topics,
            "supervision_requests": requests,
            "defenses": defenses,
            "staff": staff,
            "students": students,
        }
