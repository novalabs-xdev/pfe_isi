from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "ADMIN", "Administrateur"
    STAFF = "STAFF", "Enseignant / Personnel"
    STUDENT = "STUDENT", "Étudiant"


class TopicStatus(models.TextChoices):
    DRAFT = "DRAFT", "Brouillon"
    PUBLISHED = "PUBLISHED", "Publié"
    ARCHIVED = "ARCHIVED", "Archivé"


class ProjectStatus(models.TextChoices):
    EN_COURS = "EN_COURS", "En cours"
    VALIDABLE_SOUTENANCE = "VALIDABLE_SOUTENANCE", "Validable soutenance"
    SOUTENANCE_PLANIFIEE = "SOUTENANCE_PLANIFIEE", "Soutenance planifiée"
    EVALUE = "EVALUE", "Évalué"
    CLOS = "CLOS", "Clos"


class SupervisionRequestStatus(models.TextChoices):
    PENDING = "PENDING", "En attente"
    ACCEPTED = "ACCEPTED", "Acceptée"
    REJECTED = "REJECTED", "Refusée"
    LOCKED = "LOCKED", "Verrouillée"
    CANCELLED = "CANCELLED", "Annulée"


class DeliverableStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Soumis"
    CHANGES_REQUESTED = "CHANGES_REQUESTED", "Corrections demandées"
    APPROVED = "APPROVED", "Approuvé"


class DefenseStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Planifiée"
    COMPLETED = "COMPLETED", "Terminée"
    CANCELLED = "CANCELLED", "Annulée"
