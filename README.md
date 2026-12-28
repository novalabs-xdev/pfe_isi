# SupPFE — Plateforme de Gestion des PFE (ISI-Suptech)

MVP de la plateforme de gestion des Projets de Fin d'Études (ISI-Suptech), structuré selon une séparation nette des couches (`domain` / `services` / `persistence` / `api`) avec **Django 5**, **Django REST Framework**, **PostgreSQL 16** et **Docker Compose**.

## Arborescence

```text
.
├── agent.md
├── agents/
├── backend/
│   ├── Dockerfile
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── asgi.py
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   └── apps/
│       └── suppfe/
│           ├── apps.py
│           ├── domain/       # Entités, règles métier, machine à états, ports
│           ├── services/     # Cas d'usage et orchestration
│           ├── persistence/  # Modèles Django ORM et adaptateurs
│           └── api/          # Vues DRF, serializers, permissions RBAC
├── docs/
│   └── ai/
│       ├── mvp_pfe_isi_suptech.md
│       ├── architecture.md
│       └── business_rules.md
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── src/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── docker-compose.yml
├── .env.example
└── start.sh
```

## Démarrage rapide (Docker)

```bash
cp .env.example .env   # si .env n'existe pas encore
./start.sh -d
```

Ou directement via Docker Compose :

```bash
docker compose up --build -d
```

## Vérification des services

```bash
# État des conteneurs et healthchecks
docker compose ps

# Vérifier l'API et la connexion PostgreSQL
curl -s http://localhost:8000/api/v1/health/

# Vérifier le frontend + proxy API
curl -s http://localhost:8080/api/v1/health/

# Peupler la base avec les données de démonstration
docker compose exec -T backend python manage.py seed_demo

# Lancer tous les contrôles qualité (check, migrations, pytest >= 80%, ruff, node --check)
./scripts/check.sh

# Lancer les tests E2E Playwright (après `cd e2e && npm install && npx playwright install chromium`)
cd e2e && npm test

# Mode production (DEBUG=False, secret fort obligatoire, gunicorn sans reload)
docker compose -f docker-compose.prod.yml up --build -d
```

- Frontend : `http://localhost:8080/`
- API Healthcheck : `http://localhost:8000/api/v1/health/`
- Documentation OpenAPI (Swagger) : `http://localhost:8000/api/docs/`
