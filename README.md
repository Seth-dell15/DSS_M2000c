# DSS_M2000c — Decision Support System pour Mirage 2000C (DCS World)

Prototype V1 de système d'aide à la décision (Decision Support System) pour le
**Mirage 2000C** dans **DCS World**. Il accepte des snapshots de télémétrie,
évalue des règles configurées de carburant et d'enveloppe, puis restitue les
recommandations priorisées. Les limites et seuils ne sont pas certifiés; le
script Export Lua fourni reste à valider dans DCS.

## Objectifs du projet

- **Suivi carburant V1** : alerte Bingo configurable; estimation de débit
  possible avec historique valide. La navigation et le calcul certifié de
  marge retour ne sont pas fournis.
- **Domaine de vol V1** : alertes selon les limites explicitement configurées et les états de configuration disponibles.
- **Priorisation** : restitution des recommandations métier sans recalcul UI.
- **Testabilité hors DCS** : rejeu de traces de vol et exécution des tests sans lancer DCS World.

## Architecture logicielle

Le projet suit une **Architecture Hexagonale (Ports & Adapters)** orientée événements :

- `src/telemetry/` : adaptateurs UDP/JSON et rejeu; le script de départ DCS
  est dans `scripts/dcs/Export.lua`.
- `src/dss/` : cœur métier (modèles d'état du Mirage 2000C, règles de décision, priorisation).
- `src/ui/` : présentateur console par défaut et sortie structurée niveau 1 prête pour un adaptateur compagnon; aucune fenêtre graphique n'est livrée.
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

Les limites connues de cette V1 et les suites prévues sont détaillées dans la
section dédiée de [docs/architecture.md](docs/architecture.md).