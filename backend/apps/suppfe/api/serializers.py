from decimal import Decimal

from rest_framework import serializers

from apps.suppfe.domain.enums import SupervisionRequestStatus, TopicStatus, UserRole
from apps.suppfe.domain.state_machine import get_allowed_transitions
from apps.suppfe.persistence.models import (
    Defense,
    DefenseJury,
    Deliverable,
    Evaluation,
    Message,
    PlatformSettings,
    Project,
    ProjectMember,
    StaffProfile,
    StudentProfile,
    SupervisionRequest,
    Topic,
    User,
)
from apps.suppfe.services.use_cases import compute_defense_average, user_is_admin


class StudentProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentProfile
        fields = ("matricule", "level")


class StaffProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffProfile
        fields = ("specialty", "grade", "can_supervise", "can_be_juror", "max_supervisions")


class UserSerializer(serializers.ModelSerializer):
    student_profile = StudentProfileSerializer(read_only=True)
    staff_profile = StaffProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = ("id", "email", "full_name", "role", "student_profile", "staff_profile")


class SupervisorPublicSerializer(serializers.ModelSerializer):
    specialty = serializers.CharField(source="staff_profile.specialty", read_only=True)
    grade = serializers.CharField(source="staff_profile.grade", read_only=True)

    class Meta:
        model = User
        fields = ("id", "full_name", "specialty", "grade")


class StudentPublicSerializer(serializers.ModelSerializer):
    matricule = serializers.CharField(source="student_profile.matricule", read_only=True, default="")
    level = serializers.CharField(source="student_profile.level", read_only=True, default="")

    class Meta:
        model = User
        fields = ("id", "full_name", "email", "matricule", "level")


class TopicSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)

    class Meta:
        model = Topic
        fields = ("id", "author", "author_name", "title", "description", "status", "max_students", "created_at")
        read_only_fields = ("id", "author", "created_at")


class ProjectMemberSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    student_email = serializers.EmailField(source="student.email", read_only=True)

    class Meta:
        model = ProjectMember
        fields = ("id", "student", "student_name", "student_email", "role_in_group")


class ProjectSerializer(serializers.ModelSerializer):
    advisor_name = serializers.CharField(source="advisor.full_name", read_only=True, default=None)
    topic_title = serializers.CharField(source="topic.title", read_only=True, default=None)
    members = ProjectMemberSerializer(many=True, read_only=True)
    is_locked = serializers.BooleanField(read_only=True)
    allowed_transitions = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = (
            "id",
            "topic",
            "topic_title",
            "advisor",
            "advisor_name",
            "title",
            "description",
            "status",
            "locked_at",
            "is_locked",
            "allowed_transitions",
            "members",
            "created_at",
        )
        read_only_fields = ("id", "advisor", "status", "locked_at", "created_at")

    def get_allowed_transitions(self, obj: Project) -> list[str]:
        return get_allowed_transitions(obj.status)

    def validate_topic(self, topic: Topic | None) -> Topic | None:
        if topic is None:
            return None
        request = self.context.get("request")
        if request and not user_is_admin(request.user) and topic.status != TopicStatus.PUBLISHED:
            raise serializers.ValidationError("Seul un sujet au statut PUBLISHED peut être associé à un projet.")
        return topic


class SupervisionRequestSerializer(serializers.ModelSerializer):
    project_title = serializers.CharField(source="project.title", read_only=True)
    advisor_name = serializers.CharField(source="advisor.full_name", read_only=True)

    class Meta:
        model = SupervisionRequest
        fields = (
            "id",
            "project",
            "project_title",
            "advisor",
            "advisor_name",
            "status",
            "decision_note",
            "decided_at",
            "created_at",
        )
        read_only_fields = ("id", "status", "decision_note", "decided_at", "created_at")

    def validate_advisor(self, advisor: User) -> User:
        if (
            not advisor.is_active
            or advisor.role != UserRole.STAFF
            or not hasattr(advisor, "staff_profile")
            or not advisor.staff_profile.can_supervise
        ):
            raise serializers.ValidationError(
                "L'encadreur sélectionné doit être un enseignant actif autorisé à encadrer."
            )
        return advisor

    def validate(self, attrs: dict) -> dict:
        project = attrs.get("project")
        advisor = attrs.get("advisor")
        if project and advisor:
            if SupervisionRequest.objects.filter(
                project=project,
                advisor=advisor,
                status=SupervisionRequestStatus.PENDING,
            ).exists():
                raise serializers.ValidationError(
                    {"detail": "Une demande d'encadrement PENDING existe déjà pour ce projet et cet encadreur."}
                )
        return attrs


class DeliverableSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Deliverable
        fields = (
            "id",
            "project",
            "uploaded_by",
            "uploaded_by_name",
            "title",
            "version",
            "download_url",
            "sha256",
            "mime_type",
            "file_size",
            "status",
            "feedback",
            "created_at",
        )
        read_only_fields = fields

    def get_download_url(self, obj: Deliverable) -> str:
        return f"/api/v1/deliverables/{obj.pk}/download/"


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_role = serializers.CharField(source="sender.role", read_only=True)

    class Meta:
        model = Message
        fields = ("id", "project", "sender", "sender_name", "sender_role", "body", "created_at")
        read_only_fields = ("id", "project", "sender", "created_at")


class EvaluationSerializer(serializers.ModelSerializer):
    juror_name = serializers.CharField(source="juror.full_name", read_only=True)
    score = serializers.DecimalField(
        max_digits=4, decimal_places=2, min_value=Decimal("0.00"), max_value=Decimal("20.00")
    )

    class Meta:
        model = Evaluation
        fields = ("id", "defense", "juror", "juror_name", "score", "comment", "submitted_at")
        read_only_fields = ("id", "defense", "juror", "submitted_at")


class DefenseJurySerializer(serializers.ModelSerializer):
    juror_name = serializers.CharField(source="juror.full_name", read_only=True)
    juror_email = serializers.EmailField(source="juror.email", read_only=True)

    class Meta:
        model = DefenseJury
        fields = ("id", "juror", "juror_name", "juror_email")


class DefenseSerializer(serializers.ModelSerializer):
    project_title = serializers.CharField(source="project.title", read_only=True)
    jury_members = DefenseJurySerializer(many=True, read_only=True)
    evaluations = EvaluationSerializer(many=True, read_only=True)
    average_score = serializers.SerializerMethodField()

    class Meta:
        model = Defense
        fields = (
            "id",
            "project",
            "project_title",
            "scheduled_at",
            "duration_min",
            "room_or_link",
            "status",
            "jury_members",
            "evaluations",
            "average_score",
        )

    def get_average_score(self, obj: Defense) -> str | None:
        avg = compute_defense_average(obj)
        return str(avg) if avg is not None else None

    def validate_project(self, project: Project) -> Project:
        if self.instance is not None and project.pk != self.instance.project_id:
            raise serializers.ValidationError("Le projet associé à une soutenance est immuable.")
        return project


class StaffCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    specialty = serializers.CharField(max_length=120)
    grade = serializers.CharField(max_length=80)
    can_supervise = serializers.BooleanField(default=False)
    can_be_juror = serializers.BooleanField(default=False)
    max_supervisions = serializers.IntegerField(min_value=0, max_value=50, default=5)


class StudentCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    matricule = serializers.CharField(max_length=50)
    level = serializers.CharField(max_length=50)


class StaffListSerializer(serializers.ModelSerializer):
    staff_profile = StaffProfileSerializer(read_only=True)
    supervised_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "full_name", "role", "staff_profile", "supervised_count")

    def get_supervised_count(self, obj: User) -> int:
        return obj.supervised_projects.count()


class PlatformSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSettings
        fields = ("platform_name", "primary_color", "secondary_color", "logo_url", "favicon_url", "updated_at")
        read_only_fields = ("updated_at",)
