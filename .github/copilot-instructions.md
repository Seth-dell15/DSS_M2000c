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

## 4. Journalisation locale
- Ne jamais modifier ni référencer `.copilot-logs/` dans les fichiers versionnés ou les messages de commit.
- Garder chaque modification ciblée, lisible et couverte par des tests pertinents.