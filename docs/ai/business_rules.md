# Règles Métiers & Sécurité — SupPFE

| ID | Domaine | Règle implémentée | Criticité |
|---|---|---|---|
| `BR-001` | Git | Interdiction absolue de tout `Co-Authored-By` mentionnant un agent IA (hook `.githooks/commit-msg`). | Critique |
| `BR-002` | RBAC Projets | Un étudiant non membre reçoit `403` sur projet, livrables, messagerie et évaluations. Un étudiant membre ne peut ni modifier/supprimer le projet ni gérer les membres (`403`). | Critique |
| `BR-003` | RBAC Jury | Un membre du jury accède en lecture seule au projet et aux livrables, n'a aucun accès à la messagerie (`403`) et ne peut noter que la soutenance dont il est membre. | Critique |
| `BR-004` | Encadrement | Seul un `STAFF` actif avec `can_supervise=True` peut être demandé ; doublons `PENDING` interdits ; acceptation verrouille atomiquement (`select_for_update`) le projet et annule les autres demandes `PENDING`. | Critique |
| `BR-005` | Livrables | Formats PDF (`%PDF-`) et ZIP (`PK...`) vérifiés par magic bytes, taille max 25 Mo, version incrémentale atomique, empreinte SHA-256, téléchargement exclusivement via `GET /api/v1/deliverables/{id}/download/` protégé RBAC. | Critique |
| `BR-006` | Soutenances | Planification réservée à `ADMIN` ou encadreur du projet, uniquement au statut `VALIDABLE_SOUTENANCE`, avec `juror_ids` non vide de `STAFF` actifs `can_be_juror=True` ; transition automatique vers `SOUTENANCE_PLANIFIEE`. | Critique |
| `BR-007` | Évaluations | `Decimal(4,2)` fini (`is_finite()`), borné `[0.00, 20.00]` inclus, unicité `(defense, juror)`, moyenne calculée côté serveur. | Critique |
| `BR-008` | Sécurité Web | Échappement HTML (`escapeHtml`) sur toutes les données serveur côté SPA, rotation + blacklist JWT, extensions branding whitelisted (max 2 Mo), `DEBUG=False` par défaut. | Critique |
