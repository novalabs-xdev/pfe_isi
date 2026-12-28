#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "Création de .env depuis .env.example..."
  cp .env.example .env
fi

echo "Démarrage de SupPFE (PostgreSQL + Django) avec Docker..."
docker compose up --build --remove-orphans "$@"
