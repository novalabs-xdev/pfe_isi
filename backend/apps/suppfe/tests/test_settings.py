import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.suppfe.persistence.models import User


@pytest.mark.django_db
def test_branding_upload_magic_bytes_and_serving_with_debug_false(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.DEBUG = False

    admin = User.objects.create_superuser(email="b_adm@test.edu", password="StrongPassword123!", full_name="Adm")
    client = APIClient()
    client.force_authenticate(user=admin)

    # SVG interdit (vecteur XSS)
    svg = SimpleUploadedFile("logo.svg", b"<svg onload=alert(1)></svg>", content_type="image/svg+xml")
    assert client.patch("/api/v1/settings/", {"logo": svg}).status_code == 400

    # Faux PNG (mauvais magic bytes)
    fake_png = SimpleUploadedFile("logo.png", b"NOT_A_PNG", content_type="image/png")
    assert client.patch("/api/v1/settings/", {"logo": fake_png}).status_code == 400

    # Vrai PNG accepté et servi publiquement même avec DEBUG=False
    real_png = SimpleUploadedFile("logo.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, content_type="image/png")
    resp = client.patch("/api/v1/settings/", {"logo": real_png, "platform_name": "SupPFE Prod"})
    assert resp.status_code == 200
    assert resp.data["logo_url"] == "/media/branding/logo.png"

    anon = APIClient()
    media_resp = anon.get("/media/branding/logo.png")
    assert media_resp.status_code == 200
    assert anon.get("/media/branding/../deliverables/secret.pdf").status_code == 404
