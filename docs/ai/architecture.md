# Architecture Agentique

## Vue d'ensemble

Le projet combine **Django** (gestion des données, authentification, vues/API, administration) avec une couche **agentique** modulaire située dans `agents/`.

```mermaid
flowchart TD
    User["Utilisateur / Requête Django"] --> Views["Apps Django (apps/)"]
    Views --> Orchestrator["Orchestrateur (agents/orchestrator.py)"]
    Orchestrator --> Rules["Moteur de Règles Métiers (agents/rules.py)"]
    Orchestrator --> Agents["Agents Spécialisés (agents/)"]
    Agents --> Rules
    Rules --> Decision["Validation & Garde-fous"]
    Decision --> Views
```

> **Note sur `agents/`** : le dossier `agents/` à la racine est un squelette d'orchestration agentique générique préparé pour les extensions IA futures ; il n'est pas encore branché sur les cas d'usage Django du MVP (`backend/apps/suppfe/services/`).

## Composants

1. **`agents/base.py`** : Classe abstraite `BaseAgent` définissant l'interface commune (`name`, `role`, `execute()`).
2. **`agents/rules.py`** : Registre et évaluateur de règles métiers (`BusinessRule`, `RuleEngine`) garantissant que chaque action d'un agent respecte les contraintes du domaine.
3. **`agents/orchestrator.py`** : Coordonne l'exécution des agents et applique le `RuleEngine` avant et après chaque étape.
4. **`docs/ai/prompts/`** : Stockage des prompts versionnés, séparés du code Python.
5. **`docs/ai/workflows/`** : Spécifications des enchaînements d'agents.
