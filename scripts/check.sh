#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "[1/5] Django system check..."
docker compose exec -T backend python manage.py check

echo "[2/5] Django migrations check..."
docker compose exec -T backend python manage.py makemigrations --check --dry-run

echo "[3/5] Pytest + couverture (>= 80%)..."
docker compose exec -T -e COVERAGE_FILE=/tmp/.coverage backend pytest apps/suppfe/tests/ -q

echo "[4/5] Ruff lint..."
docker compose exec -T backend ruff check /app --no-cache --select E,F,I --ignore E501 --exclude /app/apps/suppfe/migrations

echo "[5/5] Frontend JS syntax check..."
node --check frontend/src/app.js

echo "ALL CHECKS PASSED."
