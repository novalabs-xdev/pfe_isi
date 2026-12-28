from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from apps.suppfe.domain.enums import UserRole
from apps.suppfe.domain.state_machine import DomainRuleViolation
from apps.suppfe.persistence.models import StaffProfile, StudentProfile, User


def _assert_strong_password(password: str) -> None:
    try:
        validate_password(password)
    except DjangoValidationError as exc:
        raise DomainRuleViolation(" ".join(exc.messages)) from exc


class UserFactory:
    """Factory centralisée pour créer des utilisateurs avec leurs profils métier."""

    @staticmethod
    @transaction.atomic
    def create_staff(
        *,
        email: str,
        full_name: str,
        password: str,
        specialty: str,
        grade: str,
        can_supervise: bool = False,
        can_be_juror: bool = False,
        max_supervisions: int = 5,
    ) -> User:
        _assert_strong_password(password)
        user = User.objects.create_user(
            email=email.strip().lower(),
            password=password,
            full_name=full_name.strip(),
            role=UserRole.STAFF,
        )
        StaffProfile.objects.create(
            user=user,
            specialty=specialty.strip(),
            grade=grade.strip(),
            can_supervise=can_supervise,
            can_be_juror=can_be_juror,
            max_supervisions=max_supervisions,
        )
        return user

    @staticmethod
    @transaction.atomic
    def create_student(
        *,
        email: str,
        full_name: str,
        password: str,
        matricule: str,
        level: str,
    ) -> User:
        _assert_strong_password(password)
        user = User.objects.create_user(
            email=email.strip().lower(),
            password=password,
            full_name=full_name.strip(),
            role=UserRole.STUDENT,
        )
        StudentProfile.objects.create(
            user=user,
            matricule=matricule.strip(),
            level=level.strip(),
        )
        return user
