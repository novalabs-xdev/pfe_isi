import hashlib
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.suppfe.domain.enums import (
    DefenseStatus,
    DeliverableStatus,
    ProjectStatus,
    SupervisionRequestStatus,
    TopicStatus,
    UserRole,
)
from apps.suppfe.persistence.models import (
    Defense,
    DefenseJury,
    Deliverable,
    Evaluation,
    Message,
    Project,
    ProjectMember,
    StaffProfile,
    StudentProfile,
    SupervisionRequest,
    Topic,
    User,
)


class Command(BaseCommand):
    help = "Peuple la base PostgreSQL avec un jeu de données de démonstration idempotent pour SupPFE."

    def handle(self, *args, **options) -> None:
        now = timezone.now()

        # 1. Utilisateurs & profils cumulables
        admin_user, created = User.objects.get_or_create(
            email="admin@isi-suptech.edu",
            defaults={
                "full_name": "Admin ISI-Suptech",
                "role": UserRole.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin_user.set_password("Admin1234!")
            admin_user.save()

        advisor, created = User.objects.get_or_create(
            email="encadreur@isi-suptech.edu",
            defaults={"full_name": "Dr. Amina Diallo", "role": UserRole.STAFF},
        )
        if created:
            advisor.set_password("Staff1234!")
            advisor.save()
        StaffProfile.objects.get_or_create(
            user=advisor,
            defaults={
                "specialty": "Génie Logiciel",
                "grade": "Maître de Conférences",
                "can_supervise": True,
                "can_be_juror": True,
                "max_supervisions": 6,
            },
        )

        juror, created = User.objects.get_or_create(
            email="jury@isi-suptech.edu",
            defaults={"full_name": "Pr. Karim Benali", "role": UserRole.STAFF},
        )
        if created:
            juror.set_password("Staff1234!")
            juror.save()
        StaffProfile.objects.get_or_create(
            user=juror,
            defaults={
                "specialty": "Systèmes Distribués",
                "grade": "Professeur",
                "can_supervise": False,
                "can_be_juror": True,
                "max_supervisions": 0,
            },
        )

        teacher, created = User.objects.get_or_create(
            email="enseignant@isi-suptech.edu",
            defaults={"full_name": "Dr. Samba Fall", "role": UserRole.STAFF},
        )
        if created:
            teacher.set_password("Staff1234!")
            teacher.save()
        StaffProfile.objects.get_or_create(
            user=teacher,
            defaults={
                "specialty": "Bases de Données",
                "grade": "Enseignant Chercheur",
                "can_supervise": False,
                "can_be_juror": False,
                "max_supervisions": 0,
            },
        )

        student1, created = User.objects.get_or_create(
            email="etudiant1@isi-suptech.edu",
            defaults={"full_name": "Moussa Ndiaye", "role": UserRole.STUDENT},
        )
        if created:
            student1.set_password("Student1234!")
            student1.save()
        StudentProfile.objects.get_or_create(
            user=student1,
            defaults={"matricule": "ISI-2026-001", "level": "Master 2"},
        )

        student2, created = User.objects.get_or_create(
            email="etudiant2@isi-suptech.edu",
            defaults={"full_name": "Fatou Sow", "role": UserRole.STUDENT},
        )
        if created:
            student2.set_password("Student1234!")
            student2.save()
        StudentProfile.objects.get_or_create(
            user=student2,
            defaults={"matricule": "ISI-2026-002", "level": "Master 2"},
        )

        # 2. Sujets
        topic1, _ = Topic.objects.get_or_create(
            title="Plateforme de suivi académique des PFE",
            defaults={
                "author": advisor,
                "description": "Conception et réalisation d'une plateforme web sécurisée de gestion des PFE.",
                "status": TopicStatus.PUBLISHED,
                "max_students": 2,
            },
        )
        topic2, _ = Topic.objects.get_or_create(
            title="Détection d'anomalies réseau par apprentissage automatique",
            defaults={
                "author": juror,
                "description": "Pipeline d'analyse de flux réseau en temps réel.",
                "status": TopicStatus.PUBLISHED,
                "max_students": 2,
            },
        )

        # 3. Projet 1 (encadrement verrouillé + livrable + messages + soutenance + évaluations)
        project1, _ = Project.objects.get_or_create(
            title="SupPFE — MVP ISI-Suptech",
            defaults={
                "topic": topic1,
                "advisor": advisor,
                "description": "Implémentation du MVP SupPFE sous Django/PostgreSQL/Docker.",
                "status": ProjectStatus.EVALUE,
                "locked_at": now - timedelta(days=30),
            },
        )
        ProjectMember.objects.get_or_create(
            project=project1, student=student1, defaults={"role_in_group": "Chef de projet"}
        )

        SupervisionRequest.objects.get_or_create(
            project=project1,
            advisor=advisor,
            defaults={
                "status": SupervisionRequestStatus.LOCKED,
                "decision_note": "Sujet validé et encadrement verrouillé.",
                "decided_at": now - timedelta(days=30),
            },
        )

        sample_bytes = b"%PDF-1.4 Demo Deliverable SupPFE v1"
        from pathlib import Path

        from django.conf import settings

        rel_path = f"deliverables/project_{project1.pk}_v1.pdf"
        full_path = Path(settings.MEDIA_ROOT) / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(sample_bytes)

        Deliverable.objects.update_or_create(
            project=project1,
            version=1,
            defaults={
                "uploaded_by": student1,
                "title": "Mémoire final SupPFE",
                "file_path": rel_path,
                "sha256": hashlib.sha256(sample_bytes).hexdigest(),
                "mime_type": "application/pdf",
                "file_size": len(sample_bytes),
                "status": DeliverableStatus.APPROVED,
                "feedback": "Document conforme et validé pour soutenance.",
            },
        )

        Message.objects.get_or_create(
            project=project1,
            sender=student1,
            body="Bonjour Docteur, la version finale du mémoire est déposée.",
        )
        Message.objects.get_or_create(
            project=project1,
            sender=advisor,
            body="Merci Moussa, livrable approuvé. Bonne préparation pour la soutenance.",
        )

        defense1, _ = Defense.objects.get_or_create(
            project=project1,
            defaults={
                "scheduled_at": now - timedelta(days=1),
                "duration_min": 45,
                "room_or_link": "Salle B204",
                "status": DefenseStatus.COMPLETED,
            },
        )
        DefenseJury.objects.get_or_create(defense=defense1, juror=advisor)
        DefenseJury.objects.get_or_create(defense=defense1, juror=juror)

        Evaluation.objects.get_or_create(
            defense=defense1,
            juror=advisor,
            defaults={"score": Decimal("16.50"), "comment": "Très bonne maîtrise technique."},
        )
        Evaluation.objects.get_or_create(
            defense=defense1,
            juror=juror,
            defaults={"score": Decimal("15.75"), "comment": "Architecture solide et claire."},
        )

        # 4. Projet 2 (en cours avec demande d'encadrement en attente)
        project2, _ = Project.objects.get_or_create(
            title="Analyseur de trafic réseau IA",
            defaults={
                "topic": topic2,
                "advisor": None,
                "description": "Prototype de détection d'intrusions.",
                "status": ProjectStatus.EN_COURS,
            },
        )
        ProjectMember.objects.get_or_create(
            project=project2, student=student2, defaults={"role_in_group": "Membre"}
        )
        SupervisionRequest.objects.get_or_create(
            project=project2,
            advisor=advisor,
            defaults={"status": SupervisionRequestStatus.PENDING},
        )

        self.stdout.write(self.style.SUCCESS("Seed de démonstration SupPFE exécuté avec succès."))
