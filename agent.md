# Instructions & Règles Agents — SupPFE (`agent.md`)

Ce fichier définit les règles strictes que **tout agent IA ou collaborateur** doit respecter sur le projet **SupPFE** (Django).

## 1. Règles Git (STRICTEMENT OBLIGATOIRES)

- **INTERDICTION ABSOLUE de `Co-Authored-By` pour tout agent IA** :
  - Ne **jamais** inclure `Co-Authored-By: Claude ...`, `Co-Authored-By: Gemini ...`, `Co-Authored-By: Copilot ...`, `Co-Authored-By: ChatGPT ...`, ou toute autre mention d'un agent IA dans les messages de commit Git.
  - Les commits doivent être attribués uniquement à l'auteur humain du dépôt.
  - Un hook Git (`.githooks/commit-msg`) vérifie automatiquement cette règle et rejette tout commit non conforme.
- Utiliser des messages de commit clairs, concis et descriptifs (ex: `feat: ...`, `fix: ...`, `docs: ...`, `refactor: ...`).

## 2. Architecture du Projet

- **Framework** : Django (configuration dans `config/`).
- **Applications métier** : placées dans `apps/`, avec l'application principale `apps/suppfe/` (`apps.suppfe`).
- **Architecture agentique** : logique d'orchestration, agents spécialisés et moteur de règles dans `agents/`.
- **Documentation IA** : toute la documentation liée à l'IA (architecture, règles métiers, prompts, workflows) est centralisée dans `docs/ai/`.

## 3. Règles Métiers & Qualité

- Consulter systématiquement [`docs/ai/business_rules.md`](docs/ai/business_rules.md) avant d'implémenter une nouvelle fonctionnalité ou un nouvel agent.
- Ne jamais hardcoder de clés API ou secrets dans le code ; utiliser `.env` (non versionné) et `python-dotenv`.
- Séparer strictement :
  1. **Modèles / Données** (`apps/<app>/models.py`)
  2. **Règles métiers** (`agents/rules.py` et services dédiés)
  3. **Orchestration agentique** (`agents/orchestrator.py`)
  4. **Vues / API** (`apps/<app>/views.py`)
- Toute modification de l'architecture IA ou des règles métiers doit être documentée dans `docs/ai/`.
- **Règles UI/UX & Sécurité Frontend** :
  - Utiliser exclusivement les icônes **Lucide Icons** (`lucide`), jamais d'emojis décoratifs.
  - **Alignement strict des icônes** : toute icône doit rester sur la même ligne et parfaitement centrée verticalement avec son texte (`display: inline-flex; align-items: center; gap: 8px; line-height: 1; white-space: nowrap;` sur le conteneur et `display: block; flex-shrink: 0;` sur le `<svg>`). Si une icône est superflue, l'omettre.
  - Ne jamais afficher de badges techniques/debug (`DB connected`, `API ok`, etc.) dans l'interface utilisateur.
  - Appliquer strictement la **visibilité des menus par rôle (RBAC)** : si un utilisateur n'a pas l'autorisation sur une ressource, le menu et les actions correspondantes ne doivent pas lui être affichés (en complément du contrôle backend `403`).
  - Maintenir une mise en page plein écran, épurée, responsive, basée sur des tableaux pleine largeur, des cartes KPI, des **modales** pour toute création/édition et des **toasts** pour tout feedback utilisateur.
  - **Tableaux → Cartes sur mobile (`<= 768px`)** : tout tableau (`.data-table`) doit fournir `data-label="..."` sur chaque `<td>` afin de se transformer automatiquement en cartes empilées sur mobile.
  - **Pagination obligatoire** : toutes les listes de ressources (Projets, Sujets, Enseignants, Encadrement, Soutenances) doivent être paginées (backend DRF + contrôles de pagination frontend).
  - Mettre à jour [`docs/ai/HANDOFF.md`](docs/ai/HANDOFF.md) lors de chaque jalon important pour les agents qui prennent le relais.

## 4. Commandes Utiles

```bash
# Démarrer toute la stack (PostgreSQL + Backend + Frontend)
./start.sh -d

# Lancer tous les checks (Django check, migrations, pytest >= 80%, ruff, node --check)
./scripts/check.sh

# Peupler les données de démonstration
docker compose exec -T backend python manage.py seed_demo

# Déploiement production
docker compose -f docker-compose.prod.yml up --build -d
```
