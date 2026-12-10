# GitHub Copilot Instructions — DSS_M2000c

## 1. Rôle et cadre général
Ce dépôt implémente un Decision Support System (DSS) pour le Mirage 2000C dans DCS World.
Respecte strictement l'architecture hexagonale (Ports & Adapters) :
- `src/telemetry/` : collecte et adaptation des données DCS (aucune règle métier DSS ici).
- `src/dss/` : règles de décision, modèles d'état et logique aéronautique/tactique (aucune dépendance réseau ou UI).
- `src/ui/` : affichage, overlay ou sortie compagnon (aucune règle métier ni parsing brut de trame).
- `tests/` : tests unitaires (`unit/`), d'intégration (`integration/`) et de bout en bout (`e2e/`).
- `docs/` : documentation technique et Architecture Decision Records (`adr/`).

## 2. Règles sur les branches et les push
- Ne JAMAIS pousser (`push`) ou commiter directement sur `main` ou `develop`.
- Toujours travailler sur une branche dédiée nommée selon le format :
  - `feat/<sujet-en-kebab-case>`
  - `fix/<sujet-en-kebab-case>`
  - `docs/<sujet-en-kebab-case>`
  - `test/<sujet-en-kebab-case>`
- Les push de travail se font uniquement sur la branche `feat/*`, `fix/*`, `docs/*` ou `test/*` active.
- L'intégration vers `develop` puis `main` passe par une Pull Request ou une validation explicite de l'orchestrateur.

## 3. Convention de commits (Conventional Commits)
Utilise systématiquement le format suivant :
`<type>(<scope>): <description courte à l'impératif en français ou anglais cohérent>`

Types autorisés :
- `feat` : nouvelle fonctionnalité
- `fix` : correction de bug
- `docs` : documentation
- `test` : ajout ou mise à jour de tests
- `refactor` : restructuration de code sans changement fonctionnel
- `chore` : configuration, outillage, CI, dépendances

Scopes autorisés :
- `telemetry`, `dss`, `ui`, `tests`, `docs`, `ci`, `repo`

Exemples valides :
- `feat(dss): add bingo fuel threshold evaluator`
- `fix(telemetry): handle missing engine rpm field in frame`
- `docs(repo): add initial copilot instructions`

## 4. Qualité des changements
- Garder chaque modification ciblée, lisible et couverte par des tests pertinents.

# Procédure CI, qualité et livraison continue — DSS_M2000c

Ce document définit les règles obligatoires que Copilot doit appliquer à chaque fonctionnalité, correction ou mise à jour livrée sur **DSS_M2000c**. Aucune livraison n'est considérée terminée sans validation locale complète et synchronisation Git.

## 1. Principes d'exécution

- **Travail incrémental** : découper la tâche en lots cohérents et livrer au fur et à mesure plutôt que d'accumuler de gros changements non validés.
- **Respect de l'architecture hexagonale** :
  - `src/dss/` ne dépend ni de `src/telemetry/` ni de `src/ui/`, et n'effectue aucune E/S réseau, fichier ou interface.
  - `src/telemetry/` adapte l'entrée externe (`FlightSnapshot`, rejeu JSONL, UDP) sans règles métier.
  - `src/ui/` consomme uniquement les modèles/événements DSS sans parser les trames ni décider.
- **Zéro secret ou seuil inventé** : ne jamais inventer de limites aéronautiques certifiées ni commiter de fichiers temporaires, caches ou secrets.

## 2. Branches et nommage des commits

- **Branches de référence** :
  - `main` : branche stable protégée.
  - `develop` : branche d'intégration active.
  - `feat/*`, `fix/*`, `docs/*`, `test/*` : branches de travail créées depuis `develop` (ou vérifier la branche active si `develop` n'existe pas encore localement).
- **Format des commits (Conventional Commits)** :
  - `feat(dss): ...`, `feat(telemetry): ...`, `feat(ui): ...`
  - `fix(dss): ...`, `fix(telemetry): ...`, `fix(ui): ...`
  - `docs(adr): ...`, `docs(ci): ...`
  - `test(...): ...`

## 3. Boucle obligatoire avant chaque commit et push

À la fin de chaque fonctionnalité ou lot de modifications :

1. **Inspecter l'état Git** :
   - Vérifier la branche courante, les fichiers modifiés/non suivis (`git status`, `git branch -vv`) et l'absence de fichiers parasites.
2. **Vérifier le lint et le style** :
   - Exécuter `ruff check .` et corriger tout avertissement ou erreur.
3. **Exécuter la suite de tests complète** :
   - Exécuter `pytest` (couvrant `tests/unit/`, `tests/integration/` et `tests/e2e/`).
   - Si seuls des fichiers de documentation ont été modifiés, relancer tout de même les contrôles (`git diff --check`, `ruff check .`, `pytest`) pour garantir un état sain.
4. **Commiter par lot logique** :
   - Stager uniquement les fichiers pertinents du lot en cours.
   - Rédiger un message de commit clair au format Conventional Commits.
5. **Pousser immédiatement vers le dépôt distant** :
   - Pousser la branche de travail (`git push -u origin <branche>` ou `git push`) dès que le commit est validé par les tests et le lint.
   - Vérifier que l'état distant est à jour et qu'il ne reste pas de changements oubliés.

## 4. Comportement en cas d'échec ou de blocage

- **Échec `ruff check .` ou `pytest`** : ne pas pousser un état cassé ; corriger la cause, relancer les vérifications et ne commiter/pousser qu'une fois les tests verts.
- **Absence de remote ou rejet `git push`** : signaler clairement l'erreur exacte, l'état local (`commit` effectué ou non) et la commande à exécuter.