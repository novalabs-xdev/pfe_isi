# Guide d'utilisation — SupPFE (ISI-Suptech)

Ce guide explique pas à pas comment récupérer les dernières mises à jour, lancer la plateforme et l'utiliser, même sans connaissance technique de Docker ou Django.

---

## 1. Mettre à jour et lancer la plateforme (Windows)

Si le projet est déjà sur votre ordinateur :

1. Ouvrez **Docker Desktop** et attendez qu'il soit bien démarré (icône en bas à droite).
2. Ouvrez un terminal **PowerShell** dans le dossier du projet (`pfe_isi`).
3. Récupérez les dernières modifications depuis GitHub :
   ```powershell
   git pull
   ```
4. Lancez toute la plateforme en une seule commande :
   ```powershell
   .\start.ps1 -d
   ```
   *(Sur Linux / Mac : `./start.sh -d`)*

> Les comptes de démonstration, sujets et dossiers d'exemple sont **créés automatiquement au démarrage**. Vous n'avez aucune autre commande à lancer.

5. Ouvrez votre navigateur sur :
   - **Plateforme SupPFE** : `http://localhost:8080/`

---

## 2. Comptes de démonstration disponibles

Sur la page de connexion, vous pouvez cliquer directement sur l'un des boutons **Comptes démo** pour pré-remplir les identifiants :

| Profil | Email | Mot de passe | Rôle dans la plateforme |
|---|---|---|---|
| **Admin** | `admin@isi-suptech.edu` | `Admin1234!` | Gestion complète (enseignants, étudiants, paramètres, sujets, dossiers, soutenances) |
| **Enseignant** | `enseignant@isi-suptech.edu` | `Staff1234!` | Consultation et proposition de sujets PFE |
| **Encadreur** | `encadreur@isi-suptech.edu` | `Staff1234!` | Acceptation/refus d'encadrement, suivi des dossiers, revue des livrables, planification de soutenances |
| **Jury** | `jury@isi-suptech.edu` | `Staff1234!` | Lecture des dossiers/livrables de ses soutenances et saisie des notes (0 à 20) |
| **Étudiant 1** | `etudiant1@isi-suptech.edu` | `Student1234!` | Création de dossier PFE, choix sujet/encadreur, dépôt de livrables, messagerie |
| **Étudiant 2** | `etudiant2@isi-suptech.edu` | `Student1234!` | Deuxième compte étudiant pour tester l'isolation entre groupes |

---

## 3. Parcours complet sur la plateforme

### Étape A — L'étudiant constitue son dossier PFE
1. Connectez-vous avec **Étudiant 1** (ou **Étudiant 2**).
2. Dans **Dossiers PFE**, cliquez sur **Nouveau dossier PFE**.
3. Sélectionnez un **Sujet choisi** (le titre se pré-remplit automatiquement) et choisissez votre **Encadreur souhaité**.
4. Validez : le dossier est créé et la demande d'encadrement est envoyée.

### Étape B — L'encadreur accepte ou refuse la demande
1. Connectez-vous avec **Encadreur** (`encadreur@isi-suptech.edu`).
2. Allez dans l'onglet **Encadrement**.
3. Cliquez sur **Accepter** (le dossier est validé et verrouillé) ou **Refuser** (le refus est signifié à l'étudiant sans supprimer son dossier, qui peut alors choisir un autre encadreur).

### Étape C — Échanges & Dépôt des livrables
1. Dans **Dossiers PFE**, cliquez sur l'icône **œil** d'un dossier pour ouvrir ses détails.
2. Les étudiants membres du dossier et l'encadreur validé peuvent échanger dans la **Messagerie du projet**.
3. L'étudiant dépose un livrable (**PDF** ou **ZIP**). Chaque dépôt incrémente la version et calcule son empreinte **SHA-256**.
4. L'encadreur peut **Télécharger**, **Approuver** ou **Demander des corrections**, puis passer le dossier au statut `VALIDABLE_SOUTENANCE`.

### Étape D — Soutenance, Notation & Procès-Verbal
1. L'encadreur (ou l'Admin) va dans **Soutenances & Notes** → **Planifier une soutenance** (date, salle/lien, membres du jury).
2. Chaque membre du **Jury** clique sur **Noter** pour saisir sa note décimale (`0.00` à `20.00`) et son appréciation. La moyenne est calculée automatiquement.
3. Cliquez sur l'icône **document** pour télécharger le **Procès-Verbal de soutenance**.

### Étape E — Personnalisation (Admin)
1. Connectez-vous avec **Admin**.
2. Dans **Paramètres**, personnalisez le nom, la couleur principale, la couleur secondaire (HEX / RGBA / HSL), le logo et le favicon.
3. Dans **Enseignants** et **Étudiants**, ajoutez de nouveaux comptes via les boutons d'ajout.

---

## 4. Arrêter la plateforme

Quand vous avez terminé, exécutez dans PowerShell :
```powershell
docker compose down
```
