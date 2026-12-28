import hashlib
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Avg, Max
from django.utils import timezone

from apps.suppfe.domain.enums import (
    DefenseStatus,
    DeliverableStatus,
    ProjectStatus,
    SupervisionRequestStatus,
    UserRole,
)
from apps.suppfe.domain.state_machine import (
    DomainRuleViolation,
    assert_project_transition,
    validate_evaluation_score,
)
from apps.suppfe.persistence.models import (
    Defense,
    DefenseJury,
    Deliverable,
    Evaluation,
    Project,
    ProjectMember,
    SupervisionRequest,
    User,
)

PDF_MAGIC = b"%PDF-"
ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")


def user_is_admin(user: User) -> bool:
    return bool(user.is_authenticated and (user.role == UserRole.ADMIN or user.is_superuser))


def user_is_project_advisor_or_admin(user: User, project: Project) -> bool:
    return user_is_admin(user) or project.advisor_id == user.id


def user_is_project_participant(user: User, project: Project) -> bool:
    if user_is_project_advisor_or_admin(user, project):
        return True
    return project.members.filter(student_id=user.id).exists()


def user_is_project_juror(user: User, project: Project) -> bool:
    return DefenseJury.objects.filter(defense__project=project, juror=user).exists()


def user_can_read_project(user: User, project: Project) -> bool:
    return user_is_project_participant(user, project) or user_is_project_juror(user, project)


def user_can_supervise(user: User) -> bool:
    if user_is_admin(user):
        return True
    return hasattr(user, "staff_profile") and user.staff_profile.can_supervise


@transaction.atomic
def accept_supervision_request(
    req_id: int, actor: User, decision_note: str = ""
) -> SupervisionRequest:
    req = SupervisionRequest.objects.select_for_update().select_related("advisor").get(pk=req_id)
    if not user_is_admin(actor) and req.advisor_id != actor.id:
        raise DomainRuleViolation("Seul l'encadreur ciblé ou un administrateur peut accepter cette demande.")
    if not user_can_supervise(req.advisor):
        raise DomainRuleViolation("Cet utilisateur ne dispose pas de la permission d'encadrement.")
    if req.status != SupervisionRequestStatus.PENDING:
        raise DomainRuleViolation("Seule une demande en attente (PENDING) peut être acceptée.")

    project = Project.objects.select_for_update().get(pk=req.project_id)
    if project.is_locked:
        raise DomainRuleViolation("Le projet est déjà verrouillé avec un encadreur.")

    now = timezone.now()
    project.advisor = req.advisor
    project.locked_at = now
    project.save(update_fields=["advisor", "locked_at"])

    req.status = SupervisionRequestStatus.LOCKED
    req.decision_note = decision_note
    req.decided_at = now
    req.save(update_fields=["status", "decision_note", "decided_at"])

    SupervisionRequest.objects.filter(
        project=project, status=SupervisionRequestStatus.PENDING
    ).exclude(pk=req.pk).update(
        status=SupervisionRequestStatus.CANCELLED,
        decision_note="Annulée automatiquement suite au verrouillage d'un encadreur.",
        decided_at=now,
    )
    return req


@transaction.atomic
def reject_supervision_request(
    req_id: int, actor: User, decision_note: str = ""
) -> SupervisionRequest:
    req = SupervisionRequest.objects.select_for_update().get(pk=req_id)
    if not user_is_admin(actor) and req.advisor_id != actor.id:
        raise DomainRuleViolation("Seul l'encadreur ciblé ou un administrateur peut refuser cette demande.")
    if req.status != SupervisionRequestStatus.PENDING:
        raise DomainRuleViolation("Seule une demande en attente (PENDING) peut être refusée.")

    req.status = SupervisionRequestStatus.REJECTED
    req.decision_note = decision_note
    req.decided_at = timezone.now()
    req.save(update_fields=["status", "decision_note", "decided_at"])
    return req


@transaction.atomic
def add_project_member(
    project: Project, student: User, role_in_group: str = "Membre"
) -> ProjectMember:
    project = Project.objects.select_for_update(of=("self",)).select_related("topic").get(pk=project.pk)
    existing = ProjectMember.objects.filter(project=project, student=student).first()
    if existing:
        return existing
    if project.topic is not None:
        current_count = project.members.count()
        if current_count >= project.topic.max_students:
            raise DomainRuleViolation(
                f"Le nombre maximum d'étudiants ({project.topic.max_students}) pour ce sujet est atteint."
            )
    return ProjectMember.objects.create(
        project=project, student=student, role_in_group=role_in_group
    )


@transaction.atomic
def transition_project_status(project: Project, target_status: str) -> Project:
    assert_project_transition(project.status, target_status)
    project.status = target_status
    project.save(update_fields=["status"])
    return project


def delete_project_deliverables_files(project: Project) -> None:
    media_root = Path(settings.MEDIA_ROOT).resolve()
    for rel_path in project.deliverables.values_list("file_path", flat=True):
        if not rel_path:
            continue
        target = (media_root / rel_path).resolve()
        if media_root in target.parents and target.is_file():
            target.unlink(missing_ok=True)


def _validate_deliverable_magic_bytes(mime_type: str, header: bytes) -> str:
    if mime_type == "application/pdf":
        if not header.startswith(PDF_MAGIC):
            raise DomainRuleViolation("Le contenu du fichier ne correspond pas à un document PDF valide.")
        return ".pdf"
    if mime_type in ("application/zip", "application/x-zip-compressed"):
        if not any(header.startswith(sig) for sig in ZIP_MAGICS):
            raise DomainRuleViolation("Le contenu du fichier ne correspond pas à une archive ZIP valide.")
        return ".zip"
    raise DomainRuleViolation(
        f"Type MIME non autorisé ({mime_type}). Formats acceptés : PDF ou ZIP."
    )


@transaction.atomic
def upload_deliverable(
    project: Project,
    uploaded_by: User,
    title: str,
    uploaded_file: UploadedFile,
) -> Deliverable:
    mime_type = uploaded_file.content_type or ""
    allowed_mimes: set[str] = getattr(
        settings,
        "DELIVERABLE_ALLOWED_MIME_TYPES",
        {"application/pdf", "application/zip", "application/x-zip-compressed"},
    )
    max_size: int = getattr(settings, "DELIVERABLE_MAX_SIZE_BYTES", 25 * 1024 * 1024)

    if mime_type not in allowed_mimes:
        raise DomainRuleViolation(
            f"Type MIME non autorisé ({mime_type}). Formats acceptés : PDF ou ZIP."
        )
    if uploaded_file.size > max_size:
        raise DomainRuleViolation("La taille du fichier dépasse la limite autorisée (25 Mo).")

    hasher = hashlib.sha256()
    chunks: list[bytes] = []
    for chunk in uploaded_file.chunks():
        hasher.update(chunk)
        chunks.append(chunk)
    header = b"".join(chunks[:2])[:8]
    ext = _validate_deliverable_magic_bytes(mime_type, header)
    digest = hasher.hexdigest()

    Project.objects.select_for_update().get(pk=project.pk)
    last_version = project.deliverables.aggregate(max_v=Max("version"))["max_v"] or 0
    next_version = last_version + 1

    rel_path = f"deliverables/project_{project.pk}_v{next_version}{ext}"
    full_path = Path(settings.MEDIA_ROOT) / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    with full_path.open("wb") as f:
        for c in chunks:
            f.write(c)

    return Deliverable.objects.create(
        project=project,
        uploaded_by=uploaded_by,
        title=title,
        version=next_version,
        file_path=rel_path,
        sha256=digest,
        mime_type=mime_type,
        file_size=uploaded_file.size,
        status=DeliverableStatus.SUBMITTED,
    )


@transaction.atomic
def review_deliverable(
    deliverable: Deliverable,
    actor: User,
    status: str,
    feedback: str = "",
) -> Deliverable:
    if not user_is_project_advisor_or_admin(actor, deliverable.project):
        raise DomainRuleViolation("Seul l'encadreur du projet ou un administrateur peut évaluer ce livrable.")
    if status not in (DeliverableStatus.APPROVED, DeliverableStatus.CHANGES_REQUESTED):
        raise DomainRuleViolation("Statut de revue invalide (APPROVED ou CHANGES_REQUESTED attendu).")

    deliverable.status = status
    deliverable.feedback = feedback
    deliverable.save(update_fields=["status", "feedback"])
    return deliverable


def _validate_juror_ids(juror_ids: list[int]) -> list[User]:
    if not isinstance(juror_ids, list) or len(juror_ids) == 0:
        raise DomainRuleViolation("Au moins un membre du jury valide est requis.")
    unique_ids = list(dict.fromkeys(juror_ids))
    jurors = list(
        User.objects.filter(
            pk__in=unique_ids,
            role=UserRole.STAFF,
            is_active=True,
            staff_profile__can_be_juror=True,
        )
    )
    if len(jurors) != len(unique_ids):
        raise DomainRuleViolation(
            "Un ou plusieurs membres du jury sont invalides ou ne disposent pas du droit can_be_juror."
        )
    return jurors


@transaction.atomic
def schedule_defense(
    *,
    project: Project,
    scheduled_at: datetime,
    duration_min: int,
    room_or_link: str,
    juror_ids: list[int],
    status: str = DefenseStatus.SCHEDULED,
) -> Defense:
    project = Project.objects.select_for_update().get(pk=project.pk)
    if project.status != ProjectStatus.VALIDABLE_SOUTENANCE:
        raise DomainRuleViolation(
            "La soutenance ne peut être planifiée que pour un projet au statut VALIDABLE_SOUTENANCE."
        )
    jurors = _validate_juror_ids(juror_ids)
    assert_project_transition(project.status, ProjectStatus.SOUTENANCE_PLANIFIEE)

    defense = Defense.objects.create(
        project=project,
        scheduled_at=scheduled_at,
        duration_min=duration_min,
        room_or_link=room_or_link,
        status=status,
    )
    DefenseJury.objects.bulk_create(
        [DefenseJury(defense=defense, juror=j) for j in jurors]
    )
    project.status = ProjectStatus.SOUTENANCE_PLANIFIEE
    project.save(update_fields=["status"])
    return defense


@transaction.atomic
def update_defense_jury(defense: Defense, juror_ids: list[int]) -> None:
    jurors = _validate_juror_ids(juror_ids)
    DefenseJury.objects.filter(defense=defense).delete()
    DefenseJury.objects.bulk_create(
        [DefenseJury(defense=defense, juror=j) for j in jurors]
    )


@transaction.atomic
def update_defense(
    defense: Defense,
    *,
    scheduled_at: datetime | None = None,
    duration_min: int | None = None,
    room_or_link: str | None = None,
    status: str | None = None,
    juror_ids: list[int] | None = None,
) -> Defense:
    defense = Defense.objects.select_for_update().get(pk=defense.pk)
    update_fields: list[str] = []
    if scheduled_at is not None:
        defense.scheduled_at = scheduled_at
        update_fields.append("scheduled_at")
    if duration_min is not None:
        defense.duration_min = duration_min
        update_fields.append("duration_min")
    if room_or_link is not None:
        defense.room_or_link = room_or_link
        update_fields.append("room_or_link")
    if status is not None:
        if status not in DefenseStatus.values:
            raise DomainRuleViolation(f"Statut de soutenance invalide : {status}.")
        defense.status = status
        update_fields.append("status")
    if update_fields:
        defense.save(update_fields=update_fields)
    if juror_ids is not None:
        update_defense_jury(defense, juror_ids)
    return defense


@transaction.atomic
def delete_defense(defense: Defense) -> None:
    defense = Defense.objects.select_for_update().select_related("project").get(pk=defense.pk)
    if defense.evaluations.exists():
        raise DomainRuleViolation(
            "Impossible de supprimer une soutenance qui possède déjà des évaluations."
        )
    project = Project.objects.select_for_update().get(pk=defense.project_id)
    defense.delete()
    if project.status == ProjectStatus.SOUTENANCE_PLANIFIEE:
        project.status = ProjectStatus.VALIDABLE_SOUTENANCE
        project.save(update_fields=["status"])


BRANDING_ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".ico"}
BRANDING_MAX_SIZE_BYTES = 2 * 1024 * 1024  # 2 Mo


def _validate_branding_magic_bytes(ext: str, header: bytes) -> None:
    if ext == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    if ext in (".jpg", ".jpeg") and header.startswith(b"\xff\xd8\xff"):
        return
    if ext == ".webp" and len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return
    if ext == ".ico" and header.startswith(b"\x00\x00\x01\x00"):
        return
    raise DomainRuleViolation(
        f"Le contenu du fichier ne correspond pas à une image {ext} valide."
    )


def save_branding_asset(uploaded: UploadedFile, field_name: str) -> str:
    ext = Path(uploaded.name).suffix.lower()
    if ext not in BRANDING_ALLOWED_EXTENSIONS:
        raise DomainRuleViolation(
            f"Extension non autorisée ({ext}). Extensions acceptées : {', '.join(sorted(BRANDING_ALLOWED_EXTENSIONS))} (SVG interdit)."
        )
    if uploaded.size > BRANDING_MAX_SIZE_BYTES:
        raise DomainRuleViolation("Fichier trop volumineux (max 2 Mo).")

    chunks: list[bytes] = list(uploaded.chunks())
    header = b"".join(chunks[:2])[:16]
    _validate_branding_magic_bytes(ext, header)

    branding_dir = Path(settings.MEDIA_ROOT) / "branding"
    branding_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{field_name}{ext}"
    target = branding_dir / filename
    with target.open("wb") as f:
        for chunk in chunks:
            f.write(chunk)
    return f"/media/branding/{filename}"


def compute_defense_average(defense: Defense) -> Decimal | None:
    # Évite les requêtes N+1 si les évaluations sont déjà préchargées
    prefetched = getattr(defense, "_prefetched_objects_cache", None)
    if prefetched and "evaluations" in prefetched:
        scores = [ev.score for ev in prefetched["evaluations"]]
        if not scores:
            return None
        avg = sum(scores, Decimal("0.00")) / Decimal(len(scores))
        return avg.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    avg = defense.evaluations.aggregate(avg_score=Avg("score"))["avg_score"]
    if avg is None:
        return None
    return Decimal(str(avg)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@transaction.atomic
def submit_evaluation(
    defense: Defense,
    juror: User,
    score: Decimal,
    comment: str = "",
) -> Evaluation:
    if not DefenseJury.objects.filter(defense=defense, juror=juror).exists():
        raise DomainRuleViolation("Seul un membre du jury affecté à cette soutenance peut soumettre une note.")

    validated_score = validate_evaluation_score(score)

    if Evaluation.objects.filter(defense=defense, juror=juror).exists():
        raise DomainRuleViolation("Vous avez déjà soumis une évaluation pour cette soutenance.")

    return Evaluation.objects.create(
        defense=defense,
        juror=juror,
        score=validated_score,
        comment=comment,
    )
