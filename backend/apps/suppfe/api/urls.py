from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.suppfe.api.health import HealthCheckView
from apps.suppfe.api.views import (
    DashboardFacadeView,
    DefenseEvaluationsView,
    DefensePVExportView,
    DefenseViewSet,
    DeliverableDownloadView,
    DeliverableReviewView,
    MeView,
    PlatformSettingsView,
    ProjectDeliverablesView,
    ProjectMessagesView,
    ProjectViewSet,
    StaffListView,
    StudentListView,
    SupervisionRequestViewSet,
    SupervisorListView,
    ThrottledTokenObtainPairView,
    ThrottledTokenRefreshView,
    TopicViewSet,
)

router = DefaultRouter()
router.register("topics", TopicViewSet, basename="topic")
router.register("projects", ProjectViewSet, basename="project")
router.register("supervision-requests", SupervisionRequestViewSet, basename="supervision-request")
router.register("defenses", DefenseViewSet, basename="defense")

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="api-health"),
    path("dashboard/", DashboardFacadeView.as_view(), name="dashboard-facade"),
    path("settings/", PlatformSettingsView.as_view(), name="platform-settings"),
    path("staff/", StaffListView.as_view(), name="staff-list"),
    path("supervisors/", SupervisorListView.as_view(), name="supervisor-list"),
    path("students/", StudentListView.as_view(), name="student-list"),
    path("auth/login/", ThrottledTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/refresh/", ThrottledTokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("projects/<int:project_id>/deliverables/", ProjectDeliverablesView.as_view(), name="project-deliverables"),
    path("deliverables/<int:deliverable_id>/download/", DeliverableDownloadView.as_view(), name="deliverable-download"),
    path("deliverables/<int:deliverable_id>/review/", DeliverableReviewView.as_view(), name="deliverable-review"),
    path("projects/<int:project_id>/messages/", ProjectMessagesView.as_view(), name="project-messages"),
    path("defenses/<int:defense_id>/evaluations/", DefenseEvaluationsView.as_view(), name="defense-evaluations"),
    path("defenses/<int:defense_id>/pv/", DefensePVExportView.as_view(), name="defense-pv"),
    path("", include(router.urls)),
]
