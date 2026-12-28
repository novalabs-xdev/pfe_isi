import hashlib
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.suppfe.domain.enums import (
    DefenseStatus,
    ProjectStatus,
    SupervisionRequestStatus,
    TopicStatus,
    UserRole,
)
from apps.suppfe.persistence.models import (
    Defense,
    DefenseJury,
    Project,
    ProjectMember,
    StaffProfile,
    SupervisionRequest,
    Topic,
    User,
)


@pytest.fixture(autouse=True)
def isolated_media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.DELIVERABLES_ROOT = tmp_path / "deliverables"


@pytest.mark.django_db
def test_student_isolation_403_on_other_project_and_evaluations():
    s1 = User.objects.create_user(email="s1@test.edu", password="pw", full_name="S1", role=UserRole.STUDENT)
    s2 = User.objects.create_user(email="s2@test.edu", password="pw", full_name="S2", role=UserRole.STUDENT)
    project = Project.objects.create(title="Projet S1", status=ProjectStatus.SOUTENANCE_PLANIFIEE)
    ProjectMember.objects.create(project=project, student=s1)
    defense = Defense.objects.create(
        project=project, scheduled_at=timezone.now() + timedelta(days=1), room_or_link="Salle 1"
    )

    client = APIClient()
    client.force_authenticate(user=s2)

    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 403
    assert client.get(f"/api/v1/projects/{project.id}/deliverables/").status_code == 403
    assert client.get(f"/api/v1/projects/{project.id}/messages/").status_code == 403
    assert client.get(f"/api/v1/defenses/{defense.id}/evaluations/").status_code == 403


@pytest.mark.django_db
def test_student_member_cannot_modify_delete_or_add_member():
    adv = User.objects.create_user(email="adv@test.edu", password="pw", full_name="Adv", role=UserRole.STAFF)
    s1 = User.objects.create_user(email="s1@test.edu", password="pw", full_name="S1", role=UserRole.STUDENT)
    s2 = User.objects.create_user(email="s2@test.edu", password="pw", full_name="S2", role=UserRole.STUDENT)
    project = Project.objects.create(title="Projet Membre", advisor=adv, status=ProjectStatus.EN_COURS)
    ProjectMember.objects.create(project=project, student=s1)

    client = APIClient()
    client.force_authenticate(user=s1)
    assert client.patch(f"/api/v1/projects/{project.id}/", {"title": "Hacked"}, format="json").status_code == 403
    assert client.delete(f"/api/v1/projects/{project.id}/").status_code == 403
    assert client.post(f"/api/v1/projects/{project.id}/members/", {"student": s2.id}, format="json").status_code == 403

    client.force_authenticate(user=adv)
    assert client.patch(f"/api/v1/projects/{project.id}/", {"title": "Updated"}, format="json").status_code == 200
    assert client.post(f"/api/v1/projects/{project.id}/members/", {"student": s2.id}, format="json").status_code == 201


@pytest.mark.django_db
def test_accept_supervision_locks_project_and_cancels_competing_requests():
    adv1 = User.objects.create_user(email="a1@test.edu", password="pw", full_name="A1", role=UserRole.STAFF)
    adv2 = User.objects.create_user(email="a2@test.edu", password="pw", full_name="A2", role=UserRole.STAFF)
    s1 = User.objects.create_user(email="s1@test.edu", password="pw", full_name="S1", role=UserRole.STUDENT)
    StaffProfile.objects.create(user=adv1, specialty="GL", grade="MC", can_supervise=True)
    StaffProfile.objects.create(user=adv2, specialty="IA", grade="MC", can_supervise=True)

    project = Project.objects.create(title="Projet Lock", status=ProjectStatus.EN_COURS)
    ProjectMember.objects.create(project=project, student=s1)
    r1 = SupervisionRequest.objects.create(project=project, advisor=adv1)
    r2 = SupervisionRequest.objects.create(project=project, advisor=adv2)

    # Doublon PENDING et advisor étudiant rejetés
    client = APIClient()
    client.force_authenticate(user=s1)
    assert client.post("/api/v1/supervision-requests/", {"project": project.id, "advisor": adv1.id}, format="json").status_code == 400
    assert client.post("/api/v1/supervision-requests/", {"project": project.id, "advisor": s1.id}, format="json").status_code == 400

    client.force_authenticate(user=adv1)
    resp = client.post(f"/api/v1/supervision-requests/{r1.id}/accept/", {"decision_note": "OK"}, format="json")

    assert resp.status_code == 200
    project.refresh_from_db()
    r1.refresh_from_db()
    r2.refresh_from_db()

    assert project.advisor_id == adv1.id
    assert project.locked_at is not None
    assert r1.status == SupervisionRequestStatus.LOCKED
    assert r2.status == SupervisionRequestStatus.CANCELLED


@pytest.mark.django_db
def test_topic_ownership_enforced():
    t1 = User.objects.create_user(email="t1@test.edu", password="pw", full_name="T1", role=UserRole.STAFF)
    t2 = User.objects.create_user(email="t2@test.edu", password="pw", full_name="T2", role=UserRole.STAFF)
    topic = Topic.objects.create(author=t1, title="Sujet T1", description="Desc", status=TopicStatus.PUBLISHED)

    client = APIClient()
    client.force_authenticate(user=t2)
    assert len(client.get("/api/v1/topics/").data["results"]) == 1
    assert client.patch(f"/api/v1/topics/{topic.id}/", {"title": "Volé"}, format="json").status_code == 403
    assert client.delete(f"/api/v1/topics/{topic.id}/").status_code == 403

    client.force_authenticate(user=t1)
    assert client.patch(f"/api/v1/topics/{topic.id}/", {"title": "Modifié"}, format="json").status_code == 200


@pytest.mark.django_db
def test_deliverable_magic_bytes_versioning_sha256_and_protected_download():
    student = User.objects.create_user(email="st@test.edu", password="pw", full_name="ST", role=UserRole.STUDENT)
    outsider = User.objects.create_user(email="out@test.edu", password="pw", full_name="Out", role=UserRole.STUDENT)
    juror = User.objects.create_user(email="jur@test.edu", password="pw", full_name="Jur", role=UserRole.STAFF)
    project = Project.objects.create(title="Projet Livrable", status=ProjectStatus.EN_COURS)
    ProjectMember.objects.create(project=project, student=student)
    defense = Defense.objects.create(project=project, scheduled_at=timezone.now() + timedelta(days=1), room_or_link="B1")
    DefenseJury.objects.create(defense=defense, juror=juror)

    client = APIClient()
    client.force_authenticate(user=student)

    # Faux PDF (magic bytes invalides) -> 400
    fake_pdf = SimpleUploadedFile("fake.pdf", b"<html>not a pdf</html>", content_type="application/pdf")
    assert client.post(f"/api/v1/projects/{project.id}/deliverables/", {"title": "Faux", "file": fake_pdf}).status_code == 400

    # Vrai PDF v1 + v2
    content1 = b"%PDF-1.4 version 1"
    f1 = SimpleUploadedFile("v1.pdf", content1, content_type="application/pdf")
    resp1 = client.post(f"/api/v1/projects/{project.id}/deliverables/", {"title": "Rapport", "file": f1})
    assert resp1.status_code == 201
    assert resp1.data["version"] == 1
    assert resp1.data["sha256"] == hashlib.sha256(content1).hexdigest()
    deliv_id = resp1.data["id"]

    content2 = b"%PDF-1.4 version 2"
    f2 = SimpleUploadedFile("v2.pdf", content2, content_type="application/pdf")
    resp2 = client.post(f"/api/v1/projects/{project.id}/deliverables/", {"title": "Rapport v2", "file": f2})
    assert resp2.status_code == 201
    assert resp2.data["version"] == 2

    # Téléchargement protégé
    anon = APIClient()
    assert anon.get(f"/api/v1/deliverables/{deliv_id}/download/").status_code == 401

    client.force_authenticate(user=outsider)
    assert client.get(f"/api/v1/deliverables/{deliv_id}/download/").status_code == 403

    client.force_authenticate(user=student)
    assert client.get(f"/api/v1/deliverables/{deliv_id}/download/").status_code == 200

    client.force_authenticate(user=juror)
    assert client.get(f"/api/v1/deliverables/{deliv_id}/download/").status_code == 200


@pytest.mark.django_db
def test_defense_scheduling_rules_and_transition():
    adv = User.objects.create_user(email="adv@test.edu", password="pw", full_name="Adv", role=UserRole.STAFF)
    other_staff = User.objects.create_user(email="os@test.edu", password="pw", full_name="OS", role=UserRole.STAFF)
    juror = User.objects.create_user(email="j@test.edu", password="pw", full_name="J", role=UserRole.STAFF)
    StaffProfile.objects.create(user=adv, specialty="GL", grade="MC", can_supervise=True, can_be_juror=True)
    StaffProfile.objects.create(user=other_staff, specialty="IA", grade="MC", can_supervise=True, can_be_juror=False)
    StaffProfile.objects.create(user=juror, specialty="SR", grade="Pr", can_supervise=False, can_be_juror=True)

    project = Project.objects.create(title="Projet Def", advisor=adv, status=ProjectStatus.EN_COURS)
    payload = {
        "project": project.id,
        "scheduled_at": (timezone.now() + timedelta(days=2)).isoformat(),
        "duration_min": 45,
        "room_or_link": "Salle A2",
        "juror_ids": [juror.id],
    }

    client = APIClient()
    # Autre staff non encadreur -> 403
    client.force_authenticate(user=other_staff)
    assert client.post("/api/v1/defenses/", payload, format="json").status_code == 403

    # Encadreur mais projet EN_COURS -> 400
    client.force_authenticate(user=adv)
    assert client.post("/api/v1/defenses/", payload, format="json").status_code == 400

    # Transition vers VALIDABLE_SOUTENANCE
    assert client.post(f"/api/v1/projects/{project.id}/transition/", {"status": ProjectStatus.VALIDABLE_SOUTENANCE}, format="json").status_code == 200

    # Juror invalide (can_be_juror=False) -> 400
    bad_payload = {**payload, "juror_ids": [other_staff.id]}
    assert client.post("/api/v1/defenses/", bad_payload, format="json").status_code == 400

    # Planification valide -> 201 + projet passe à SOUTENANCE_PLANIFIEE
    resp = client.post("/api/v1/defenses/", payload, format="json")
    assert resp.status_code == 201
    project.refresh_from_db()
    assert project.status == ProjectStatus.SOUTENANCE_PLANIFIEE


@pytest.mark.django_db
def test_evaluation_bounds_nan_infinity_and_jury_membership():
    juror = User.objects.create_user(email="j@test.edu", password="pw", full_name="J", role=UserRole.STAFF)
    outsider = User.objects.create_user(email="o@test.edu", password="pw", full_name="O", role=UserRole.STAFF)
    project = Project.objects.create(title="Projet Jury", status=ProjectStatus.SOUTENANCE_PLANIFIEE)
    defense = Defense.objects.create(
        project=project,
        scheduled_at=timezone.now() + timedelta(days=1),
        room_or_link="Salle A1",
        status=DefenseStatus.SCHEDULED,
    )
    DefenseJury.objects.create(defense=defense, juror=juror)

    client = APIClient()
    client.force_authenticate(user=outsider)
    assert client.post(f"/api/v1/defenses/{defense.id}/evaluations/", {"score": "15.00"}, format="json").status_code == 400

    client.force_authenticate(user=juror)
    for bad in ("NaN", "Infinity", "-Infinity", "-0.01", "20.01"):
        assert client.post(f"/api/v1/defenses/{defense.id}/evaluations/", {"score": bad}, format="json").status_code == 400

    resp = client.post(f"/api/v1/defenses/{defense.id}/evaluations/", {"score": "17.25", "comment": "Bien"}, format="json")
    assert resp.status_code == 201
    assert Decimal(resp.data["score"]) == Decimal("17.25")


@pytest.mark.django_db
def test_jury_read_only_access_and_transition_restriction():
    adv = User.objects.create_user(email="adv@test.edu", password="pw", full_name="Adv", role=UserRole.STAFF)
    juror = User.objects.create_user(email="jur@test.edu", password="pw", full_name="Jur", role=UserRole.STAFF)
    project = Project.objects.create(title="Projet Jury RO", advisor=adv, status=ProjectStatus.SOUTENANCE_PLANIFIEE)
    defense = Defense.objects.create(project=project, scheduled_at=timezone.now() + timedelta(days=1), room_or_link="A1")
    DefenseJury.objects.create(defense=defense, juror=juror)

    client = APIClient()
    client.force_authenticate(user=juror)
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 200
    assert client.get(f"/api/v1/projects/{project.id}/deliverables/").status_code == 200
    assert client.get(f"/api/v1/projects/{project.id}/messages/").status_code == 403
    assert client.post(f"/api/v1/projects/{project.id}/transition/", {"status": ProjectStatus.EVALUE}, format="json").status_code == 403


@pytest.mark.django_db
def test_platform_settings_upload_validation_and_supervisors_rbac():
    admin = User.objects.create_superuser(email="adm@test.edu", password="pw", full_name="Adm")
    student = User.objects.create_user(email="stu@test.edu", password="pw", full_name="Stu", role=UserRole.STUDENT)

    client = APIClient()
    client.force_authenticate(user=student)
    assert client.get("/api/v1/supervisors/").status_code == 200
    assert client.get("/api/v1/staff/").status_code == 403
    assert client.get("/api/v1/students/").status_code == 403

    client.force_authenticate(user=admin)
    bad_ext = SimpleUploadedFile("virus.exe", b"MZ...", content_type="application/octet-stream")
    assert client.patch("/api/v1/settings/", {"logo": bad_ext}).status_code == 400


@pytest.mark.django_db
def test_admin_can_create_student_and_export_defense_pv():
    admin = User.objects.create_superuser(email="adm2@test.edu", password="pw", full_name="Adm2")
    staff = User.objects.create_user(email="stf@test.edu", password="pw", full_name="Stf", role=UserRole.STAFF)
    outsider = User.objects.create_user(email="out2@test.edu", password="pw", full_name="Out2", role=UserRole.STUDENT)

    client = APIClient()
    payload = {
        "full_name": "Awa Diop",
        "email": "awa.diop@test.edu",
        "password": "StrongPassword123!",
        "matricule": "ISI-2026-999",
        "level": "Master 2",
    }
    client.force_authenticate(user=staff)
    assert client.post("/api/v1/students/", payload, format="json").status_code == 403

    client.force_authenticate(user=admin)
    resp = client.post("/api/v1/students/", payload, format="json")
    assert resp.status_code == 201
    assert resp.data["matricule"] == "ISI-2026-999"

    # Export PV de soutenance
    project = Project.objects.create(title="Projet PV", advisor=staff, status=ProjectStatus.EVALUE)
    defense = Defense.objects.create(
        project=project, scheduled_at=timezone.now(), room_or_link="Salle PV", status=DefenseStatus.COMPLETED
    )

    client.force_authenticate(user=outsider)
    assert client.get(f"/api/v1/defenses/{defense.id}/pv/").status_code == 403

    client.force_authenticate(user=staff)
    pv_resp = client.get(f"/api/v1/defenses/{defense.id}/pv/")
    assert pv_resp.status_code == 200
    assert b"PROCES-VERBAL DE SOUTENANCE" in pv_resp.content
    assert b"Projet PV" in pv_resp.content


@pytest.mark.django_db
def test_project_member_limit_and_group_messaging():
    adv = User.objects.create_user(email="m_adv@test.edu", password="StrongPassword123!", full_name="Adv", role=UserRole.STAFF)
    s1 = User.objects.create_user(email="m_s1@test.edu", password="StrongPassword123!", full_name="S1", role=UserRole.STUDENT)
    s2 = User.objects.create_user(email="m_s2@test.edu", password="StrongPassword123!", full_name="S2", role=UserRole.STUDENT)
    s3 = User.objects.create_user(email="m_s3@test.edu", password="StrongPassword123!", full_name="S3", role=UserRole.STUDENT)
    topic = Topic.objects.create(author=adv, title="Sujet Max 2", description="Desc", status=TopicStatus.PUBLISHED, max_students=2)
    project = Project.objects.create(title="Projet Binôme", topic=topic, advisor=adv, status=ProjectStatus.EN_COURS)
    ProjectMember.objects.create(project=project, student=s1)

    client = APIClient()
    client.force_authenticate(user=adv)
    # 2e étudiant autorisé
    assert client.post(f"/api/v1/projects/{project.id}/members/", {"student": s2.id}, format="json").status_code == 201
    # 3e étudiant refusé (max_students=2 atteint)
    assert client.post(f"/api/v1/projects/{project.id}/members/", {"student": s3.id}, format="json").status_code == 400

    # Communication entre coéquipiers et encadreur sur le même projet
    client.force_authenticate(user=s1)
    assert client.post(f"/api/v1/projects/{project.id}/messages/", {"body": "Salut coéquipier"}, format="json").status_code == 201
    client.force_authenticate(user=s2)
    assert len(client.get(f"/api/v1/projects/{project.id}/messages/").data) == 1
    assert client.post(f"/api/v1/projects/{project.id}/messages/", {"body": "Bien reçu !"}, format="json").status_code == 201
    client.force_authenticate(user=adv)
    assert len(client.get(f"/api/v1/projects/{project.id}/messages/").data) == 2
