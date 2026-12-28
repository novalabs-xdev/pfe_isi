# Spécifications Techniques & MVP — Plateforme de Gestion des PFE (ISI-Suptech)

Ce document consolide le mémoire de fin de cycle en corrigeant les incohérences identifiées dans la modélisation initiale et définit le périmètre exact du MVP à implémenter sous Docker.

## 1. Corrections des incohérences du mémoire initial

1. **Rôles et profils cumulables** :
   - *Problème initial* : 5 acteurs dans les cas d'utilisation (`Étudiant`, `Enseignant`, `Encadreur`, `Membre du jury`, `Administrateur`), mais le diagramme de classes omet `MembreJury`.
   - *Correction* : `User` possède un rôle principal (`ADMIN`, `STAFF`, `STUDENT`). Les enseignants/encadreurs/membres du jury sont gérés via `StaffProfile` et des permissions granulaires cumulables (`can_supervise`, `can_be_juror`).
2. **Workflow d'affectation et verrouillage (RG06–RG08)** :
   - *Problème initial* : le diagramme de séquence prévoit une validation/refus et un verrouillage, mais aucune entité dédiée n'existe dans le MLD.
   - *Correction* : création de l'entité `SupervisionRequest` (`PENDING`, `ACCEPTED`, `REJECTED`, `CANCELLED`) et d'un champ `locked_at` sur `Project`.
3. **Versioning et intégrité des livrables** :
   - *Problème initial* : les retours et nouvelles versions sont décrits dans la Figure 4 sans traçabilité de version dans la base.
   - *Correction* : ajout de `version` (entier incrémental par projet), `sha256` (empreinte d'intégrité), `file_size`, `mime_type`, `status` (`SUBMITTED`, `CHANGES_REQUESTED`, `APPROVED`) et `feedback`.
4. **Précision des notes et unicité** :
   - *Problème initial* : `Evaluation.note` en `float`.
   - *Correction* : type `DECIMAL(4,2)` avec contrainte stricte `[0.00, 20.00]` et contrainte d'unicité `(defense_id, juror_id)`.
5. **Cloisonnement de la messagerie** :
   - *Correction* : tout message appartient obligatoirement à un `Project`, et seul un membre du projet (étudiants du groupe, encadreur validé ou admin) peut lire/écrire.
6. **Machine à états explicite du projet** :
   - `DRAFT` -> `SUPERVISION_PENDING` -> `IN_PROGRESS` -> `READY_FOR_DEFENSE` -> `DEFENSE_SCHEDULED` -> `EVALUATED` -> `CLOSED`.
7. **Standardisation de la stack** :
   - Abandon de l'ambiguïté XAMPP/MySQL/PostgreSQL. Stack unique : **PostgreSQL 16 + Django 5 + Django REST Framework + Docker Compose**.

---

## 2. Architecture cible et Stack technique

- **Base de données** : `postgres:16-alpine` (volume persistant `postgres_data`).
- **Backend** : Python 3.12, Django 5, DRF, SimpleJWT, `drf-spectacular` (OpenAPI/Swagger).
  - Séparation des couches : `api/` (vues, serializers), `services/` (logique métier & transitions d'états), `models/` (persistance), `permissions/` (RBAC & appartenance projet).
- **Frontend** : SPA légère (React + Vite + Tailwind CSS ou templates découplés) servie par Nginx en build multi-stage. Interface sobre, orientée productivité.
- **Stockage fichiers** : Volume Docker nommé `deliverables_data` monté sur `/app/media/deliverables`.
- **Sécurité** : Hachage Argon2/PBKDF2, JWT (access/refresh), validation MIME (`.pdf`, `.zip`, `.docx`) et taille max (25 Mo), contrôle strict des droits sur chaque endpoint.

---

## 3. Modèle de données relationnel (MVP)

- `users` (`id`, `email`, `password_hash`, `full_name`, `role`, `is_active`, `created_at`)
- `student_profiles` (`user_id`, `matricule`, `level`)
- `staff_profiles` (`user_id`, `specialty`, `grade`, `can_supervise`, `can_be_juror`, `max_supervisions`)
- `topics` (`id`, `author_id`, `title`, `description`, `status` [`DRAFT`, `PUBLISHED`, `ARCHIVED`], `max_students`, `created_at`)
- `projects` (`id`, `topic_id`, `advisor_id`, `title`, `description`, `status`, `locked_at`, `created_at`)
- `project_members` (`project_id`, `student_id`, `role_in_group`)
- `supervision_requests` (`id`, `project_id`, `advisor_id`, `status`, `decision_note`, `decided_at`, `created_at`)
- `deliverables` (`id`, `project_id`, `uploaded_by_id`, `title`, `version`, `file_path`, `sha256`, `mime_type`, `file_size`, `status`, `feedback`, `created_at`)
- `messages` (`id`, `project_id`, `sender_id`, `body`, `created_at`)
- `defenses` (`id`, `project_id`, `scheduled_at`, `duration_min`, `room_or_link`, `status`)
- `defense_jury` (`defense_id`, `juror_id`)
- `evaluations` (`id`, `defense_id`, `juror_id`, `score`, `comment`, `submitted_at`)

---

## 4. Endpoints REST principaux (`/api/v1/`)

- `POST /auth/login/`, `POST /auth/refresh/`, `GET /auth/me/`
- `GET/POST /topics/`, `GET/PATCH/DELETE /topics/{id}/`
- `GET/POST /projects/`, `GET/PATCH /projects/{id}/`, `POST /projects/{id}/members/`
- `GET/POST /supervision-requests/`, `POST /supervision-requests/{id}/accept/`, `POST /supervision-requests/{id}/reject/`
- `GET/POST /projects/{id}/deliverables/`, `POST /deliverables/{id}/review/`
- `GET/POST /projects/{id}/messages/`
- `GET/POST /defenses/`, `GET/PATCH /defenses/{id}/`
- `GET/POST /defenses/{id}/evaluations/`

---

## 5. Critères d'acceptation & Tests requis

1. Un étudiant ne peut pas consulter ou modifier le projet, les livrables ou les messages d'un autre groupe (`403 Forbidden`).
2. Une demande d'encadrement acceptée renseigne `advisor_id` et `locked_at` sur le projet, et passe automatiquement les autres demandes `PENDING` de ce projet en `CANCELLED`.
3. Chaque dépôt de livrable sur un projet incrémente `version` et calcule son empreinte `sha256`.
4. Une évaluation hors `[0, 20]` ou soumise par un utilisateur non membre du jury de cette soutenance est rejetée.
5. `docker compose up --build -d` démarre tous les services avec healthchecks au vert.