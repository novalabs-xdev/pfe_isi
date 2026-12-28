from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.suppfe.domain.enums import (
    DeliverableStatus,
    ProjectStatus,
    TopicStatus,
    UserRole,
)
from apps.suppfe.persistence.models import StaffProfile, Topic, User


@pytest.mark.django_db
def test_full_end_to_end_api_workflow(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path

    adv = User.objects.create_user(email="flow_adv@test.edu", password="StrongPassword123!", full_name="Adv", role=UserRole.STAFF)
    juror = User.objects.create_user(email="flow_jur@test.edu", password="StrongPassword123!", full_name="Jur", role=UserRole.STAFF)
    student = User.objects.create_user(email="flow_stu@test.edu", password="StrongPassword123!", full_name="Stu", role=UserRole.STUDENT)
    StaffProfile.objects.create(user=adv, specialty="GL", grade="MC", can_supervise=True, can_be_juror=True)
    StaffProfile.objects.create(user=juror, specialty="IA", grade="Pr", can_supervise=False, can_be_juror=True)

    topic = Topic.objects.create(author=adv, title="Sujet E2E", description="Desc", status=TopicStatus.PUBLISHED)

    client = APIClient()
    # 1. Étudiant crée un projet
    client.force_authenticate(user=student)
    p_resp = client.post("/api/v1/projects/", {"title": "Projet E2E", "topic": topic.id}, format="json")
    assert p_resp.status_code == 201
    project_id = p_resp.data["id"]

    # 2. Étudiant demande un encadrement
    req_resp = client.post("/api/v1/supervision-requests/", {"project": project_id, "advisor": adv.id}, format="json")
    assert req_resp.status_code == 201
    req_id = req_resp.data["id"]

    # 3. Encadreur accepte -> verrouillage
    client.force_authenticate(user=adv)
    assert client.post(f"/api/v1/supervision-requests/{req_id}/accept/", {"decision_note": "OK"}, format="json").status_code == 200

    # 4. Étudiant dépose un PDF
    client.force_authenticate(user=student)
    pdf = SimpleUploadedFile("memoire.pdf", b"%PDF-1.4 contenu final", content_type="application/pdf")
    d_resp = client.post(f"/api/v1/projects/{project_id}/deliverables/", {"title": "Mémoire", "file": pdf})
    assert d_resp.status_code == 201
    deliv_id = d_resp.data["id"]

    # 5. Encadreur approuve le livrable & passe le projet en VALIDABLE_SOUTENANCE
    client.force_authenticate(user=adv)
    assert client.post(f"/api/v1/deliverables/{deliv_id}/review/", {"status": DeliverableStatus.APPROVED, "feedback": "Bien"}, format="json").status_code == 200
    assert client.post(f"/api/v1/projects/{project_id}/transition/", {"status": ProjectStatus.VALIDABLE_SOUTENANCE}, format="json").status_code == 200

    # 6. Encadreur planifie la soutenance avec jury
    def_resp = client.post(
        "/api/v1/defenses/",
        {
            "project": project_id,
            "scheduled_at": (timezone.now() + timedelta(days=3)).isoformat(),
            "duration_min": 45,
            "room_or_link": "Salle C1",
            "juror_ids": [adv.id, juror.id],
        },
        format="json",
    )
    assert def_resp.status_code == 201
    defense_id = def_resp.data["id"]

    # Changement de project sur PATCH refusé
    other_proj = client.post("/api/v1/projects/", {"title": "Autre"}, format="json").data["id"]
    assert client.patch(f"/api/v1/defenses/{defense_id}/", {"project": other_proj}, format="json").status_code == 400

    # 7. Jurés notent -> moyenne serveur exacte
    client.force_authenticate(user=juror)
    assert client.post(f"/api/v1/defenses/{defense_id}/evaluations/", {"score": "16.50", "comment": "Très bien"}, format="json").status_code == 201
    client.force_authenticate(user=adv)
    assert client.post(f"/api/v1/defenses/{defense_id}/evaluations/", {"score": "17.50", "comment": "Excellent"}, format="json").status_code == 201

    detail = client.get(f"/api/v1/defenses/{defense_id}/").data
    assert Decimal(detail["average_score"]) == Decimal("17.00")

    # Suppression d'une soutenance déjà évaluée refusée (400)
    assert client.delete(f"/api/v1/defenses/{defense_id}/").status_code == 400
