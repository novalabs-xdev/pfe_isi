from pathlib import Path

import pytest
from django.core.management import call_command

from apps.suppfe.persistence.models import Deliverable, User


@pytest.mark.django_db
def test_seed_demo_is_idempotent_and_writes_real_deliverable(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_demo")
    count_users_1 = User.objects.count()
    deliv = Deliverable.objects.first()
    assert deliv is not None
    assert (Path(settings.MEDIA_ROOT) / deliv.file_path).is_file()

    # Deuxième exécution idempotente
    call_command("seed_demo")
    assert User.objects.count() == count_users_1
