import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.suppfe.domain.enums import UserRole
from apps.suppfe.persistence.models import User


@pytest.mark.django_db
def test_jwt_login_refresh_rotation_and_blacklist():
    cache.clear()
    User.objects.create_user(
        email="jwt@test.edu", password="StrongPassword123!", full_name="JWT User", role=UserRole.STUDENT
    )
    client = APIClient()

    # 401 sans token
    assert client.get("/api/v1/auth/me/").status_code == 401

    # Mauvais mot de passe -> 401
    assert client.post("/api/v1/auth/login/", {"email": "jwt@test.edu", "password": "wrong"}, format="json").status_code == 401

    # Login valide
    resp = client.post(
        "/api/v1/auth/login/", {"email": "jwt@test.edu", "password": "StrongPassword123!"}, format="json"
    )
    assert resp.status_code == 200
    access = resp.data["access"]
    refresh = resp.data["refresh"]

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert client.get("/api/v1/auth/me/").status_code == 200

    # Refresh avec rotation -> ancien refresh blacklisté
    ref_resp = client.post("/api/v1/auth/refresh/", {"refresh": refresh}, format="json")
    assert ref_resp.status_code == 200
    assert ref_resp.data["refresh"] != refresh

    # Réutilisation de l'ancien refresh -> 401
    reuse = client.post("/api/v1/auth/refresh/", {"refresh": refresh}, format="json")
    assert reuse.status_code == 401


@pytest.mark.django_db
def test_auth_login_throttling():
    cache.clear()
    client = APIClient()
    statuses = []
    for _ in range(7):
        r = client.post("/api/v1/auth/login/", {"email": "nobody@test.edu", "password": "bad"}, format="json")
        statuses.append(r.status_code)
    assert 429 in statuses
