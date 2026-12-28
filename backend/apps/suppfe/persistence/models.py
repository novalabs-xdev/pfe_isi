from decimal import Decimal

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.suppfe.domain.enums import (
    DefenseStatus,
    DeliverableStatus,
    ProjectStatus,
    SupervisionRequestStatus,
    TopicStatus,
    UserRole,
)


class UserManager(BaseUserManager["User"]):
    def create_user(
        self,
        email: str,
        password: str | None = None,
        full_name: str = "",
        role: str = UserRole.STUDENT,
        **extra_fields,
    ) -> "User":
        if not email:
            raise ValueError("L'adresse email est obligatoire.")
        email = self.normalize_email(email)
        user = self.model(email=email, full_name=full_name, role=role, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        full_name: str = "Administrateur",
        **extra_fields,
    ) -> "User":
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(
            email=email,
            password=password,
            full_name=full_name,
            role=UserRole.ADMIN,
            **extra_fields,
        )


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(max_length=20, choices=UserRole.choices, default=UserRole.STUDENT)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.email})"


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    matricule = models.CharField(max_length=50, unique=True)
    level = models.CharField(max_length=50)

    class Meta:
        db_table = "student_profiles"

    def __str__(self) -> str:
        return f"{self.matricule} - {self.user.full_name}"


class StaffProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="staff_profile")
    specialty = models.CharField(max_length=120)
    grade = models.CharField(max_length=80)
    can_supervise = models.BooleanField(default=False)
    can_be_juror = models.BooleanField(default=False)
    max_supervisions = models.PositiveIntegerField(default=5)

    class Meta:
        db_table = "staff_profiles"

    def __str__(self) -> str:
        return f"{self.user.full_name} ({self.grade})"


class Topic(models.Model):
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="authored_topics")
    title = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=TopicStatus.choices, default=TopicStatus.DRAFT)
    max_students = models.PositiveSmallIntegerField(default=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "topics"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class Project(models.Model):
    topic = models.ForeignKey(
        Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects"
    )
    advisor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="supervised_projects"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=30, choices=ProjectStatus.choices, default=ProjectStatus.EN_COURS
    )
    locked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "projects"
        ordering = ["-created_at"]

    @property
    def is_locked(self) -> bool:
        return self.locked_at is not None

    def __str__(self) -> str:
        return f"{self.title} [{self.status}]"


class ProjectMember(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="members")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="project_memberships")
    role_in_group = models.CharField(max_length=80, default="Membre")

    class Meta:
        db_table = "project_members"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "student"], name="uniq_project_member"
            )
        ]

    def __str__(self) -> str:
        return f"{self.student.full_name} -> {self.project.title}"


class SupervisionRequest(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="supervision_requests"
    )
    advisor = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="received_supervision_requests"
    )
    status = models.CharField(
        max_length=20,
        choices=SupervisionRequestStatus.choices,
        default=SupervisionRequestStatus.PENDING,
    )
    decision_note = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "supervision_requests"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Demande #{self.id} ({self.project.title} -> {self.advisor.full_name})"


class Deliverable(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="deliverables")
    uploaded_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="uploaded_deliverables"
    )
    title = models.CharField(max_length=200)
    version = models.PositiveIntegerField()
    file_path = models.CharField(max_length=500)
    sha256 = models.CharField(max_length=64)
    mime_type = models.CharField(max_length=100)
    file_size = models.PositiveBigIntegerField()
    status = models.CharField(
        max_length=25, choices=DeliverableStatus.choices, default=DeliverableStatus.SUBMITTED
    )
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "deliverables"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "version"], name="uniq_deliverable_project_version"
            )
        ]

    def __str__(self) -> str:
        return f"{self.title} v{self.version}"


class Message(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.PROTECT, related_name="sent_messages")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "messages"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Message #{self.id} sur {self.project.title}"


class Defense(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="defense")
    scheduled_at = models.DateTimeField()
    duration_min = models.PositiveIntegerField(default=45)
    room_or_link = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20, choices=DefenseStatus.choices, default=DefenseStatus.SCHEDULED
    )

    class Meta:
        db_table = "defenses"
        ordering = ["scheduled_at"]

    def __str__(self) -> str:
        return f"Soutenance - {self.project.title}"


class DefenseJury(models.Model):
    defense = models.ForeignKey(Defense, on_delete=models.CASCADE, related_name="jury_members")
    juror = models.ForeignKey(User, on_delete=models.CASCADE, related_name="jury_assignments")

    class Meta:
        db_table = "defense_jury"
        constraints = [
            models.UniqueConstraint(
                fields=["defense", "juror"], name="uniq_defense_juror"
            )
        ]

    def __str__(self) -> str:
        return f"{self.juror.full_name} @ {self.defense}"


class Evaluation(models.Model):
    defense = models.ForeignKey(Defense, on_delete=models.CASCADE, related_name="evaluations")
    juror = models.ForeignKey(User, on_delete=models.PROTECT, related_name="submitted_evaluations")
    score = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("20.00")),
        ],
    )
    comment = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evaluations"
        constraints = [
            models.UniqueConstraint(
                fields=["defense", "juror"], name="uniq_evaluation_defense_juror"
            ),
            models.CheckConstraint(
                condition=Q(score__gte=Decimal("0.00")) & Q(score__lte=Decimal("20.00")),
                name="chk_evaluation_score_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.score}/20 par {self.juror.full_name}"


class PlatformSettings(models.Model):
    """Paramètres globaux de personnalisation de la plateforme (singleton)."""

    platform_name = models.CharField(max_length=100, default="SupPFE · ISI-Suptech")
    primary_color = models.CharField(max_length=50, default="#1e40af")
    secondary_color = models.CharField(max_length=50, default="#3b82f6")
    logo_url = models.CharField(max_length=500, blank=True, default="")
    favicon_url = models.CharField(max_length=500, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platform_settings"

    @classmethod
    def get_solo(cls) -> "PlatformSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self) -> str:
        return self.platform_name
