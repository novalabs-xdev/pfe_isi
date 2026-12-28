import mimetypes
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.db.models import Q, QuerySet
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.suppfe.api.permissions import IsAdminUserRole, IsStaffOrAdmin
from apps.suppfe.api.serializers import (
    DefenseSerializer,
    DeliverableSerializer,
    EvaluationSerializer,
    MessageSerializer,
    PlatformSettingsSerializer,
    ProjectMemberSerializer,
    ProjectSerializer,
    StaffCreateSerializer,
    StaffListSerializer,
    StudentCreateSerializer,
    StudentPublicSerializer,
    SupervisionRequestSerializer,
    SupervisorPublicSerializer,
    TopicSerializer,
    UserSerializer,
)
from apps.suppfe.domain.enums import UserRole
from apps.suppfe.domain.state_machine import DomainRuleViolation
from apps.suppfe.persistence.models import (
    Defense,
    Deliverable,
    Message,
    PlatformSettings,
    Project,
    ProjectMember,
    StudentProfile,
    SupervisionRequest,
    Topic,
    User,
)
from apps.suppfe.services.dashboard_facade import DashboardFacade
from apps.suppfe.services.factories import UserFactory
from apps.suppfe.services.use_cases import (
    accept_supervision_request,
    add_project_member,
    delete_defense,
    delete_project_deliverables_files,
    reject_supervision_request,
    review_deliverable,
    save_branding_asset,
    schedule_defense,
    submit_evaluation,
    transition_project_status,
    update_defense,
    upload_deliverable,
    user_can_read_project,
    user_is_admin,
    user_is_project_advisor_or_admin,
    user_is_project_participant,
)


class ThrottledTokenObtainPairView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class BrandingMediaView(APIView):
    """Sert uniquement MEDIA_ROOT/branding/<filename> en toute sécurité, même avec DEBUG=False."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request, filename: str) -> FileResponse:
        if "/" in filename or "\\" in filename or ".." in filename:
            raise Http404("Fichier introuvable.")
        branding_root = (Path(settings.MEDIA_ROOT) / "branding").resolve()
        target = (branding_root / filename).resolve()
        if branding_root not in target.parents or not target.is_file():
            raise Http404("Fichier introuvable.")
        content_type, _ = mimetypes.guess_type(str(target))
        return FileResponse(target.open("rb"), content_type=content_type or "application/octet-stream")


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)


class TopicViewSet(viewsets.ModelViewSet):
    serializer_class = TopicSerializer

    def get_queryset(self) -> QuerySet[Topic]:
        from apps.suppfe.domain.enums import TopicStatus

        user: User = self.request.user
        base = Topic.objects.select_related("author")
        if user_is_admin(user) or user.role == UserRole.STAFF:
            return base
        return base.filter(status=TopicStatus.PUBLISHED)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsStaffOrAdmin()]
        return [IsAuthenticated()]

    def _assert_topic_owner_or_admin(self, topic: Topic) -> None:
        if not user_is_admin(self.request.user) and topic.author_id != self.request.user.id:
            raise PermissionDenied("Seul l'auteur du sujet ou un administrateur peut le modifier ou le supprimer.")

    def perform_create(self, serializer: TopicSerializer) -> None:
        serializer.save(author=self.request.user)

    def perform_update(self, serializer: TopicSerializer) -> None:
        self._assert_topic_owner_or_admin(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance: Topic) -> None:
        self._assert_topic_owner_or_admin(instance)
        instance.delete()


class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet[Project]:
        user: User = self.request.user
        base = Project.objects.select_related("topic", "advisor").prefetch_related(
            "members__student"
        )
        if user_is_admin(user):
            return base
        if user.role == UserRole.STAFF:
            return base.filter(
                Q(advisor=user) | Q(defense__jury_members__juror=user)
            ).distinct()
        return base.filter(members__student=user).distinct()

    def get_object(self) -> Project:
        project = get_object_or_404(
            Project.objects.select_related("topic", "advisor").prefetch_related("members__student"),
            pk=self.kwargs["pk"],
        )
        if not user_can_read_project(self.request.user, project):
            raise PermissionDenied("Vous n'avez pas accès à ce projet.")
        return project

    def perform_create(self, serializer: ProjectSerializer) -> None:
        project = serializer.save()
        if self.request.user.role == UserRole.STUDENT:
            ProjectMember.objects.get_or_create(
                project=project,
                student=self.request.user,
                defaults={"role_in_group": "Chef de projet"},
            )

    def perform_update(self, serializer: ProjectSerializer) -> None:
        if not user_is_project_advisor_or_admin(self.request.user, serializer.instance):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut modifier ce projet.")
        serializer.save()

    def perform_destroy(self, instance: Project) -> None:
        if not user_is_project_advisor_or_admin(self.request.user, instance):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut supprimer ce projet.")
        delete_project_deliverables_files(instance)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="members")
    def add_member(self, request: Request, pk: int | None = None) -> Response:
        project = self.get_object()
        if not user_is_project_advisor_or_admin(request.user, project):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut gérer les membres.")
        if project.is_locked and not user_is_admin(request.user):
            raise ValidationError({"detail": "Impossible de modifier les membres d'un projet verrouillé."})
        student_id = request.data.get("student")
        role_in_group = request.data.get("role_in_group", "Membre")
        student = get_object_or_404(User, pk=student_id, role=UserRole.STUDENT, is_active=True)
        try:
            member = add_project_member(project, student, role_in_group=role_in_group)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(ProjectMemberSerializer(member).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="transition")
    def transition_status(self, request: Request, pk: int | None = None) -> Response:
        project = self.get_object()
        if not user_is_project_advisor_or_admin(request.user, project):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut changer l'état du projet.")
        target_status = request.data.get("status", "")
        try:
            updated = transition_project_status(project, target_status)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(ProjectSerializer(updated).data)


class SupervisionRequestViewSet(viewsets.ModelViewSet):
    serializer_class = SupervisionRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self) -> QuerySet[SupervisionRequest]:
        user: User = self.request.user
        base = SupervisionRequest.objects.select_related("project", "advisor")
        if user_is_admin(user):
            return base
        if user.role == UserRole.STAFF:
            return base.filter(advisor=user)
        return base.filter(project__members__student=user).distinct()

    def perform_create(self, serializer: SupervisionRequestSerializer) -> None:
        project: Project = serializer.validated_data["project"]
        if not user_is_project_participant(self.request.user, project):
            raise PermissionDenied("Vous n'êtes pas membre de ce projet.")
        if project.is_locked:
            raise ValidationError({"detail": "Ce projet est déjà verrouillé avec un encadreur."})
        serializer.save()

    @action(detail=True, methods=["post"], url_path="accept")
    def accept(self, request: Request, pk: int | None = None) -> Response:
        req_obj = get_object_or_404(SupervisionRequest, pk=pk)
        note = request.data.get("decision_note", "")
        try:
            updated = accept_supervision_request(req_obj.pk, request.user, decision_note=note)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(SupervisionRequestSerializer(updated).data)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request: Request, pk: int | None = None) -> Response:
        req_obj = get_object_or_404(SupervisionRequest, pk=pk)
        note = request.data.get("decision_note", "")
        try:
            updated = reject_supervision_request(req_obj.pk, request.user, decision_note=note)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(SupervisionRequestSerializer(updated).data)


class ProjectDeliverablesView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request: Request, project_id: int) -> Response:
        project = get_object_or_404(Project, pk=project_id)
        if not user_can_read_project(request.user, project):
            raise PermissionDenied("Accès interdit aux livrables de ce projet.")
        qs = project.deliverables.select_related("uploaded_by").all()
        return Response(DeliverableSerializer(qs, many=True).data)

    def post(self, request: Request, project_id: int) -> Response:
        project = get_object_or_404(Project, pk=project_id)
        if not user_is_project_participant(request.user, project):
            raise PermissionDenied("Seul un participant du projet peut déposer un livrable.")
        uploaded_file = request.FILES.get("file")
        title = (request.data.get("title") or "").strip()
        if not uploaded_file or not title:
            raise ValidationError({"detail": "Les champs 'title' et 'file' sont obligatoires."})
        try:
            deliverable = upload_deliverable(project, request.user, title, uploaded_file)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(DeliverableSerializer(deliverable).data, status=status.HTTP_201_CREATED)


class DeliverableDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, deliverable_id: int) -> FileResponse:
        deliverable = get_object_or_404(Deliverable.objects.select_related("project"), pk=deliverable_id)
        if not user_can_read_project(request.user, deliverable.project):
            raise PermissionDenied("Vous n'avez pas l'autorisation de télécharger ce livrable.")
        media_root = Path(settings.MEDIA_ROOT).resolve()
        full_path = (media_root / deliverable.file_path).resolve()
        if media_root not in full_path.parents or not full_path.is_file():
            raise Http404("Fichier livrable introuvable.")
        return FileResponse(
            full_path.open("rb"),
            as_attachment=True,
            filename=full_path.name,
            content_type=deliverable.mime_type or "application/octet-stream",
        )


class DeliverableReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, deliverable_id: int) -> Response:
        deliverable = get_object_or_404(Deliverable.objects.select_related("project"), pk=deliverable_id)
        new_status = request.data.get("status", "")
        feedback = request.data.get("feedback", "")
        try:
            updated = review_deliverable(deliverable, request.user, new_status, feedback)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(DeliverableSerializer(updated).data)


class ProjectMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_project(self, request: Request, project_id: int) -> Project:
        project = get_object_or_404(Project, pk=project_id)
        if not user_is_project_participant(request.user, project):
            raise PermissionDenied("Accès interdit à la messagerie de ce projet.")
        return project

    def get(self, request: Request, project_id: int) -> Response:
        project = self._get_project(request, project_id)
        qs = project.messages.select_related("sender").all()
        return Response(MessageSerializer(qs, many=True).data)

    def post(self, request: Request, project_id: int) -> Response:
        project = self._get_project(request, project_id)
        body = (request.data.get("body") or "").strip()
        if not body:
            raise ValidationError({"detail": "Le contenu du message est obligatoire."})
        msg = Message.objects.create(project=project, sender=request.user, body=body)
        return Response(MessageSerializer(msg).data, status=status.HTTP_201_CREATED)


class DefenseViewSet(viewsets.ModelViewSet):
    serializer_class = DefenseSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsStaffOrAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self) -> QuerySet[Defense]:
        user: User = self.request.user
        base = Defense.objects.select_related("project").prefetch_related(
            "jury_members__juror", "evaluations__juror"
        )
        if user_is_admin(user):
            return base
        if user.role == UserRole.STAFF:
            return base.filter(
                Q(project__advisor=user) | Q(jury_members__juror=user)
            ).distinct()
        return base.filter(project__members__student=user).distinct()

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project: Project = serializer.validated_data["project"]
        if not user_is_project_advisor_or_admin(request.user, project):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut planifier la soutenance.")
        juror_ids = request.data.get("juror_ids")
        try:
            defense = schedule_defense(
                project=project,
                scheduled_at=serializer.validated_data["scheduled_at"],
                duration_min=serializer.validated_data.get("duration_min", 45),
                room_or_link=serializer.validated_data["room_or_link"],
                juror_ids=juror_ids if isinstance(juror_ids, list) else [],
            )
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(self.get_serializer(defense).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer: DefenseSerializer) -> None:
        defense: Defense = serializer.instance
        if not user_is_project_advisor_or_admin(self.request.user, defense.project):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut modifier la soutenance.")
        juror_ids = self.request.data.get("juror_ids") if "juror_ids" in self.request.data else None
        try:
            update_defense(
                defense,
                scheduled_at=serializer.validated_data.get("scheduled_at"),
                duration_min=serializer.validated_data.get("duration_min"),
                room_or_link=serializer.validated_data.get("room_or_link"),
                status=serializer.validated_data.get("status"),
                juror_ids=juror_ids if isinstance(juror_ids, list) else ([] if juror_ids is not None else None),
            )
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc

    def perform_destroy(self, instance: Defense) -> None:
        if not user_is_project_advisor_or_admin(self.request.user, instance.project):
            raise PermissionDenied("Seul l'encadreur du projet ou un administrateur peut supprimer la soutenance.")
        try:
            delete_defense(instance)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc


class DefenseEvaluationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, defense_id: int) -> Response:
        defense = get_object_or_404(Defense.objects.select_related("project"), pk=defense_id)
        if not user_can_read_project(request.user, defense.project):
            raise PermissionDenied("Vous n'avez pas accès aux évaluations de cette soutenance.")
        qs = defense.evaluations.select_related("juror").all()
        return Response(EvaluationSerializer(qs, many=True).data)

    def post(self, request: Request, defense_id: int) -> Response:
        defense = get_object_or_404(Defense, pk=defense_id)
        raw_score = request.data.get("score")
        comment = request.data.get("comment", "")
        try:
            score = Decimal(str(raw_score))
        except (InvalidOperation, TypeError):
            raise ValidationError({"score": "La note doit être un nombre décimal valide."})
        if not score.is_finite():
            raise ValidationError({"score": "La note doit être un nombre décimal fini valide."})
        try:
            evaluation = submit_evaluation(defense, request.user, score, comment)
        except DomainRuleViolation as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(EvaluationSerializer(evaluation).data, status=status.HTTP_201_CREATED)


class StaffListView(APIView):
    """Annuaire des enseignants paginé (lecture Staff/Admin, création Admin uniquement)."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAdminUserRole()]
        return [IsAuthenticated(), IsStaffOrAdmin()]

    def get(self, request: Request) -> Response:
        qs = (
            User.objects.filter(role=UserRole.STAFF, is_active=True)
            .select_related("staff_profile")
            .prefetch_related("supervised_projects")
            .order_by("full_name")
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        if page is not None:
            return paginator.get_paginated_response(StaffListSerializer(page, many=True).data)
        return Response(StaffListSerializer(qs, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = StaffCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        email = d["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError({"email": "Un utilisateur avec cet email existe déjà."})
        try:
            user = UserFactory.create_staff(
                email=email,
                password=d["password"],
                full_name=d["full_name"],
                specialty=d["specialty"],
                grade=d["grade"],
                can_supervise=d["can_supervise"],
                can_be_juror=d["can_be_juror"],
                max_supervisions=d["max_supervisions"],
            )
        except DomainRuleViolation as exc:
            raise ValidationError({"password": str(exc)}) from exc
        return Response(StaffListSerializer(user).data, status=status.HTTP_201_CREATED)


class SupervisorListView(APIView):
    """Liste publique (authentifiée) des enseignants actifs autorisés à encadrer."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        qs = (
            User.objects.filter(
                role=UserRole.STAFF,
                is_active=True,
                staff_profile__can_supervise=True,
            )
            .select_related("staff_profile")
            .order_by("full_name")
        )
        return Response(SupervisorPublicSerializer(qs, many=True).data)


class StudentListView(APIView):
    """Annuaire des étudiants paginé (lecture Staff/Admin, création Admin uniquement)."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAdminUserRole()]
        return [IsAuthenticated(), IsStaffOrAdmin()]

    def get(self, request: Request) -> Response:
        qs = (
            User.objects.filter(role=UserRole.STUDENT, is_active=True)
            .select_related("student_profile")
            .order_by("full_name")
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        if page is not None:
            return paginator.get_paginated_response(StudentPublicSerializer(page, many=True).data)
        return Response(StudentPublicSerializer(qs, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = StudentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        email = d["email"].strip().lower()
        matricule = d["matricule"].strip()
        if User.objects.filter(email=email).exists():
            raise ValidationError({"email": "Un utilisateur avec cet email existe déjà."})
        if StudentProfile.objects.filter(matricule=matricule).exists():
            raise ValidationError({"matricule": "Un étudiant avec ce matricule existe déjà."})
        try:
            user = UserFactory.create_student(
                email=email,
                full_name=d["full_name"],
                password=d["password"],
                matricule=matricule,
                level=d["level"],
            )
        except DomainRuleViolation as exc:
            raise ValidationError({"password": str(exc)}) from exc
        return Response(StudentPublicSerializer(user).data, status=status.HTTP_201_CREATED)


class DefensePVExportView(APIView):
    """Export du Procès-Verbal de soutenance (protégé RBAC)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, defense_id: int) -> HttpResponse:
        from apps.suppfe.services.use_cases import compute_defense_average

        defense = get_object_or_404(
            Defense.objects.select_related("project__advisor").prefetch_related(
                "project__members__student", "jury_members__juror", "evaluations__juror"
            ),
            pk=defense_id,
        )
        if not user_can_read_project(request.user, defense.project):
            raise PermissionDenied("Vous n'avez pas l'autorisation d'exporter ce procès-verbal.")

        avg = compute_defense_average(defense)
        members = ", ".join(m.student.full_name for m in defense.project.members.all()) or "Aucun"
        advisor = defense.project.advisor.full_name if defense.project.advisor else "Non affecté"
        lines = [
            "============================================================",
            "  PROCES-VERBAL DE SOUTENANCE — SupPFE (ISI-Suptech)",
            "============================================================",
            f"Projet         : {defense.project.title}",
            f"Statut projet  : {defense.project.status}",
            f"Etudiants      : {members}",
            f"Encadreur      : {advisor}",
            f"Date           : {defense.scheduled_at.strftime('%Y-%m-%d %H:%M UTC')}",
            f"Duree          : {defense.duration_min} min",
            f"Salle / Lien   : {defense.room_or_link}",
            "------------------------------------------------------------",
            "EVALUATIONS DU JURY :",
        ]
        evals = list(defense.evaluations.all())
        if evals:
            for ev in evals:
                lines.append(f"  - {ev.juror.full_name} : {ev.score}/20 | {ev.comment or 'Sans commentaire'}")
        else:
            lines.append("  - Aucune evaluation soumise.")
        lines.extend([
            "------------------------------------------------------------",
            f"MOYENNE FINALE : {avg if avg is not None else 'N/A'}/20",
            "============================================================",
        ])
        content = "\n".join(lines) + "\n"
        resp = HttpResponse(content, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="pv_soutenance_{defense.pk}.txt"'
        return resp


class DashboardFacadeView(APIView):
    """Point d'entrée Facade unique pour charger tout le tableau de bord en 1 requête."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        data = DashboardFacade.build_for_user(request.user)
        return Response(
            {
                "user": UserSerializer(data["user"]).data,
                "kpis": data["kpis"],
                "projects": ProjectSerializer(data["projects"], many=True).data,
                "topics": TopicSerializer(data["topics"], many=True).data,
                "supervision_requests": SupervisionRequestSerializer(
                    data["supervision_requests"], many=True
                ).data,
                "defenses": DefenseSerializer(data["defenses"], many=True).data,
                "staff": StaffListSerializer(data["staff"], many=True).data,
                "students": StudentPublicSerializer(data["students"], many=True).data,
            }
        )


class PlatformSettingsView(APIView):
    """Paramètres globaux de la plateforme (lecture publique, édition Admin uniquement)."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsAdminUserRole()]

    def get(self, request: Request) -> Response:
        obj = PlatformSettings.get_solo()
        return Response(PlatformSettingsSerializer(obj).data)

    def patch(self, request: Request) -> Response:
        obj = PlatformSettings.get_solo()
        data = request.data.copy()

        if request.FILES:
            for field_name, url_field in (("logo", "logo_url"), ("favicon", "favicon_url")):
                uploaded = request.FILES.get(field_name)
                if not uploaded:
                    continue
                try:
                    data[url_field] = save_branding_asset(uploaded, field_name)
                except DomainRuleViolation as exc:
                    raise ValidationError({field_name: str(exc)}) from exc

        serializer = PlatformSettingsSerializer(obj, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
