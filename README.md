# DSS_M2000c — Decision Support System pour Mirage 2000C (DCS World)

Système d'aide à la décision (Decision Support System) temps réel dédié au **Mirage 2000C** dans **DCS World**.
Il collecte la télémétrie de vol depuis DCS, évalue des règles aéronautiques et tactiques spécifiques au M-2000C et affiche des recommandations claires et priorisées au pilote.

## Objectifs du projet

- **Suivi carburant et autonomie** : calcul du Bingo, de la consommation et des marges de retour terrain.
- **Domaine de vol et configuration** : alertes contextuelles selon l'enveloppe de vol et la configuration de l'appareil.
- **Aide à la décision tactique** : priorisation des informations utiles sans saturer le pilote.
- **Testabilité hors DCS** : rejeu de traces de vol et exécution des tests sans lancer DCS World.

## Architecture logicielle

Le projet suit une **Architecture Hexagonale (Ports & Adapters)** orientée événements :

- `src/telemetry/` : adaptateurs d'entrée DCS (`Export.lua`, transport UDP/JSON, rejeu de flux).
- `src/dss/` : cœur métier (modèles d'état du Mirage 2000C, règles de décision, priorisation).
- `src/ui/` : restitution des recommandations (overlay, fenêtre compagnon ou sortie console).
- `tests/` : tests unitaires (`unit/`), d'intégration (`integration/`) et de bout en bout (`e2e/`).
- `docs/` : architecture du système et décisions techniques (`adr/`).
- `.github/` : conventions Copilot (`copilot-instructions.md`) et workflows CI (`workflows/ci.yml`).

## Design Patterns principaux

- **Snapshot immuable** : chaque trame produit un état typé de l'appareil et de la situation.
- **Strategy / Rule Engine** : chaque règle (`Bingo`, `Envelope`, etc.) évalue l'état de façon isolée et explicable.
- **Observer / Event Bus** : diffusion des états et recommandations vers les consommateurs (`ui`, logs).
- **Adapter** : isolation du protocole DCS et des interfaces de sortie.

## Workflow Git et conventions

- `main` : branche stable protégée.
- `develop` : branche d'intégration active.
- `feat/*`, `fix/*`, `docs/*`, `test/*` : branches de travail créées depuis `develop`.
- **Commits** : format Conventional Commits (`feat(dss): ...`, `fix(telemetry): ...`, `docs(adr): ...`).
- **Règles Copilot** : définies dans `.github/copilot-instructions.md`.

## Point d'entrée applicatif

Installer le projet en mode éditable pour exposer le paquet `src/` :

```text
python -m pip install -e .
```

Le runner propose les modes `replay` et `live`; le seuil Bingo obligatoire se
configure dans le fichier JSON. Les paramètres réseau ne s'appliquent qu'au
mode live.

La structure attendue et les options sont illustrées dans
[l'exemple de configuration](docs/examples/config.example.json). Ses seuils et
limites sont **des valeurs d'exemple non certifiées**, à remplacer par des
valeurs vérifiées avant toute utilisation en vol. Le JSON requiert les sections
`network` et `fuel_rule`; `flight_envelope` et `runtime` sont optionnelles.
YAML n'est pas pris en charge.

```text
python -m app.cli replay --config config.json --input trace.jsonl
python -m app.cli live --config config.json
```

Les options `--bingo-fuel-kg` et `--deduplication-seconds` surchargent la
configuration pour les deux modes. En mode live, `--host` et `--port`
surchargent également le bind UDP.

Les sorties de recommandations JSON Lines sont envoyées sur `stdout`; les
diagnostics et erreurs sont envoyés sur `stderr`.

Les fondations de connexion DCS sont documentées dans
[docs/dcs-export.md](docs/dcs-export.md), avec un script de départ dans
[scripts/dcs/Export.lua](scripts/dcs/Export.lua). Ce script n'a pas encore été
validé en vol; les fonctions et unités DCS doivent être vérifiées dans la
version et l'appareil cibles.

Le rendu compact structuré de niveau 1 peut être choisi avec
`--presentation level1`; la sortie console JSON Lines habituelle reste le
défaut. Voir [docs/ui-levels.md](docs/ui-levels.md) pour le format et les
limites de fraîcheur et d'expiration.

Le cadrage des niveaux de restitution UI est décrit dans
[docs/ui-levels.md](docs/ui-levels.md). Les principes attendus pour la
connexion DCS/Export Lua et la validation de la V1 sont détaillés dans
[docs/dcs-export.md](docs/dcs-export.md). Le script de départ se trouve dans
[scripts/dcs/Export.lua](scripts/dcs/Export.lua), mais reste à valider dans
DCS World.