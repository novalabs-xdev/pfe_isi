# Handoff — SupPFE (ISI-Suptech)

Ce document permet à tout agent IA prenant le relais de comprendre immédiatement l'état du projet, son architecture, ses règles strictes et ses conventions.

## 1. Règles Non-Négociables

- **Git** : Interdiction absolue de toute mention `Co-Authored-By` pour Claude ou tout autre agent IA (vérifié automatiquement par `.githooks/commit-msg`).
- **UI/UX** :
  - Utiliser **Lucide Icons** uniquement (aucun emoji décoratif, aucun dégradé néon), avec alignement vertical parfait icône/texte (`inline-flex`, `align-items: center`, `line-height: 1`, `svg { display: block }`).
  - Ne jamais afficher de badge technique (`API: ok`, `DB: connected`) dans l'interface.
  - Interface plein écran, épurée, responsive, structurée en **cartes** et **tableaux** (tout tableau bascule automatiquement en **cartes empilées sur mobile `<= 768px`** via `data-label`, et **toutes les ressources sont paginées**).
  - Visibilité stricte des menus selon le rôle (un utilisateur ne voit jamais un menu auquel il n'a pas accès).
- **Sécurité & RBAC** :
  - Tout contrôle d'accès est appliqué **côté backend** (DRF permissions + filtrage `QuerySet`) ET **côté frontend** (masquage des menus/actions).
  - Authentification JWT (`suppfe_access` et `suppfe_refresh` dans `localStorage`).

## 2. Stack & Infrastructure Docker

- **Base de données** : PostgreSQL 16 (`suppfe_db`, volume `postgres_data`).
- **Backend** : Python 3.12, Django 5, DRF, SimpleJWT, `drf-spectacular` (`suppfe_backend`, volume `deliverables_data` sur `/app/media/deliverables`, live-mount `./backend:/app`).
- **Frontend** : SPA HTML/CSS/JS + Lucide Icons servie par Nginx (`suppfe_frontend`, live-mount `./frontend/src:/usr/share/nginx/html:ro`, proxy `/api/` et `/media/` vers `backend:8000`).
- **Lancement unique** : `./start.sh -d` (aucun redémarrage nécessaire lors des modifications de code backend ou frontend).

## 3. Architecture Backend (`backend/apps/suppfe/`)

- `domain/` : `enums.py` (états `ProjectStatus`, `SupervisionRequestStatus`, etc.) et `state_machine.py` (transitions explicites + validation `Decimal` `[0.00, 20.00]`).
- `persistence/` : `models.py` (`User`, `StudentProfile`, `StaffProfile`, `Topic`, `Project`, `ProjectMember`, `SupervisionRequest`, `Deliverable`, `Message`, `Defense`, `DefenseJury`, `Evaluation`, `PlatformSettings`).
- `services/` :
  - `use_cases.py` (verrouillage atomique d'encadrement + annulation auto des demandes concurrentes, upload livrable PDF/ZIP + SHA-256 + incrément de version, notation décimale et moyenne serveur).
  - `dashboard_facade.py` (**Pattern Facade** : `DashboardFacade` agrège en 1 seule requête `GET /api/v1/dashboard/` toutes les données et KPIs autorisés pour le rôle connecté).
  - `factories.py` (**Pattern Factory** : `UserFactory` centralise la création atomique `User` + `StaffProfile`/`StudentProfile`).
- `api/` : `permissions.py`, `serializers.py`, `views.py`, `urls.py`.

## 4. Matrice RBAC des Menus & Endpoints

| Ressource | Admin | Enseignant (`STAFF`) | Étudiant (`STUDENT`) |
|---|---|---|---|
| Projets | Tous | Encadrés / Jury | Uniquement ses projets (`403` ailleurs) |
| Sujets | Lecture + Création | Lecture + Création | Lecture seule |
| Enseignants (`/api/v1/staff/`) | Lecture + Création | Lecture seule | Interdit (`403`, menu masqué) |
| Encadrement | Toutes + Décision | Ses demandes + Décision | Ses demandes |
| Soutenances & Notes | Toutes | Ses jurys + Notation | Sa soutenance (lecture) |
| Paramètres (`/api/v1/settings/`) | Lecture + Édition | Masqué (`403` en écriture) | Masqué (`403` en écriture) |

## 5. Comptes de Démonstration (`seed_demo`)

- Admin : `admin@isi-suptech.edu` / `Admin1234!`
- Encadreur + Jury : `encadreur@isi-suptech.edu` / `Staff1234!`
- Jury : `jury@isi-suptech.edu` / `Staff1234!`
- Étudiant 1 : `etudiant1@isi-suptech.edu` / `Student1234!`
- Étudiant 2 : `etudiant2@isi-suptech.edu` / `Student1234!`

## 6. Vérification rapide

```bash
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend pytest apps/suppfe/tests/ -q
node --check frontend/src/app.js
```

### Nouveaux endpoints clés (durcissement)
- `GET /api/v1/supervisors/` : liste authentifiée des encadreurs actifs (`can_supervise=True`) pour permettre aux étudiants de demander un encadrement sans exposer `/api/v1/staff/`.
- `GET/POST /api/v1/students/` : annuaire des étudiants actifs (lecture Admin/Staff, création Admin uniquement via `UserFactory.create_student`).
- `GET /api/v1/deliverables/{id}/download/` : téléchargement protégé RBAC des livrables (participants + jury ; `/media/deliverables/` n'est jamais servi publiquement).
- `GET /api/v1/defenses/{id}/pv/` : export du Procès-Verbal de soutenance protégé RBAC.
- CI GitHub Actions : `.github/workflows/ci.yml` (`manage.py check`, `makemigrations --check`, `pytest`, `node --check`).
