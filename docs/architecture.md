# Architecture V1 — DSS_M2000c

## Périmètre

Le dépôt fournit les composants du pipeline, un orchestrateur de session dans
`src/app/runner.py` et le point d'entrée de commande `python -m app.cli`.
Les seuils et limites sont fournis par un fichier JSON chargé et validé par
`src/app/config.py`.

## Vue d'ensemble

Le système suit une architecture hexagonale (Ports & Adapters) :

- `src/telemetry/` est l'adaptateur d'entrée. Il reçoit des datagrammes UDP
  JSON, convertit les champs normalisés en `FlightSnapshot` et peut rejouer
  des traces JSONL. Il ne contient pas de règles de décision.
- `src/dss/` contient les modèles immuables, le moteur de règles, les règles
  de décision et l'Event Bus synchrone. Il ne dépend ni du réseau, ni des
  fichiers, ni de l'interface.
- `src/ui/` s'abonne aux recommandations DSS et les restitue. La V1 fournit
  un présentateur console JSON Lines par défaut et un rendu structuré de niveau
  1 optionnel, sans dépendance graphique; il ne reçoit pas les trames brutes
  et ne contient pas de logique aéronautique.
- `src/app/` compose les adaptateurs et le cœur métier pour une session de
  rejeu ou d'écoute UDP. Cette couche peut dépendre des trois autres; les
  dépendances inverses vers `app` sont interdites.

Les limites aéronautiques et seuils carburant sont fournis/configurés par
l'appelant. Un script Export Lua de départ est fourni dans
`scripts/dcs/Export.lua`, mais il n'a pas encore été validé dans DCS World.
Aucune limite certifiée pour l'appareil n'est définie par le dépôt.

## Flux de données

### Entrée UDP

1. Un émetteur DCS externe envoie un objet JSON UTF-8 par datagramme.
2. `DcsUdpReceiver` reçoit le datagramme; `parse_dcs_frame` vérifie le contrat
   versionné et construit un `FlightSnapshot`.
3. `SessionRunner` complète une enveloppe absente à partir de la configuration,
   sans remplacer celle qui est déjà présente dans le snapshot.
4. Le runner fournit au moteur l'historique chronologique borné, publie le
   snapshot puis les recommandations triées par priorité sur l'Event Bus.
5. Le présentateur sélectionné consomme les recommandations : le mode console
   (défaut) écrit un événement JSON par recommandation; le mode niveau 1 écrit
   des vues JSON compactes triées. Le runner écoute avec un timeout de polling
   afin de prendre en compte l'arrêt demandé.

Le contrat de trame et les unités sont décrits dans
[telemetry-contract.md](./telemetry-contract.md). Les champs optionnels absents
ou `null` restent inconnus. Les valeurs numériques non finies sont normalisées
en valeurs inconnues par les modèles. Une trame malformée est signalée; le
récepteur UDP la journalise (ou appelle `on_error`) puis peut recevoir les
datagrammes suivants.

### Rejeu hors DCS

`replay_jsonl(path)` utilise le même parseur que l'entrée UDP et retourne un
`ReplayResult` contenant les snapshots valides et les erreurs associées à
leurs numéros de ligne. `SessionRunner` signale chaque ligne invalide et
continue le traitement des snapshots suivants. Il retourne un résumé avec les
compteurs de snapshots, recommandations et erreurs. En mode UDP, un événement
d'arrêt, SIGTERM ou KeyboardInterrupt termine proprement la session et ferme
le socket ainsi que l'abonnement du présentateur.

## Configuration et CLI

Installer le dépôt en mode éditable pour exposer le layout `src/` :

```text
python -m pip install -e .
```

Le format est JSON strict. Les sections `network` (`host`, `port`) et
`fuel_rule` (`bingo_fuel_kg` obligatoire, seuils supportés facultatifs) sont
requises. `flight_envelope` est facultative; aucune limite aéronautique n'est
inventée si elle est absente. `runtime` est facultative et utilise les défauts
suivants : historique 8 snapshots, maximum 5 recommandations, déduplication
de 5 secondes et présentation `console`. YAML n'est pas pris en charge.

| Section | Champs | Validation / défaut |
| --- | --- | --- |
| `network` | `host`, `port` | Obligatoires; hôte non vide, port 0–65535. |
| `fuel_rule` | `bingo_fuel_kg`, `return_fuel_required_kg`, `max_fuel_flow_kg_per_hour`, `sudden_fuel_drop_kg` | `bingo_fuel_kg` obligatoire; seuils optionnels non négatifs; Bingo doit être au moins égal au carburant requis au retour. |
| `flight_envelope` | `min_airspeed_kmh`, `max_airspeed_kmh`, `max_gear_airspeed_kmh`, `max_airbrake_airspeed_kmh`, `max_mach`, `min_altitude_m`, `max_altitude_m`, `min_g`, `max_g` | Section et limites optionnelles; aucune limite implicite. |
| `runtime` | `history_limit`, `max_recommendations`, `presenter_deduplication_seconds`, `presentation` | Optionnelle; défauts : 8 snapshots, 5 recommandations, 5 secondes et `console`; présentation acceptée : `console` ou `level1`. |

L'exemple complet se trouve dans
[docs/examples/config.example.json](./examples/config.example.json). **Toutes
les valeurs numériques de cet exemple sont illustratives et non certifiées**;
elles ne doivent pas être utilisées pour le vol sans validation par des
sources aéronautiques et des procédures approuvées.

Les deux modes utilisent le même fichier JSON :

```text
python -m app.cli live --config docs/examples/config.example.json
python -m app.cli replay --config docs/examples/config.example.json --input tests/e2e/fixtures/normal_fuel_descent.jsonl
```

En mode live, `--host` et `--port` surchargent le bind UDP. Les options
`--bingo-fuel-kg`, `--deduplication-seconds` et
`--presentation {console,level1}` sont disponibles dans les deux modes.
`console` reste le défaut; `level1` émet les mises à jour compactes
structurées JSON Lines sur stdout. Les erreurs et diagnostics sont écrits sur
stderr.

## Modèles et règles DSS

`FlightSnapshot` et `FlightEnvelope` sont des dataclasses immuables et typées.
Les mesures portent leurs unités dans leurs noms (par exemple `fuel_kg`,
`indicated_airspeed_kmh`, `altitude_m`); les valeurs indisponibles sont
représentées par `None`.

Le protocole `Rule` évalue le snapshot courant et une séquence d'historique
antérieur. `RuleEngine` borne cet historique à huit snapshots par défaut et
limite les résultats à cinq recommandations. Le tri est stable : les
priorités `CRITICAL`, `HIGH`, `NORMAL`, `LOW` sont ordonnées de la plus urgente
à la moins urgente et l'ordre des règles est conservé en cas d'égalité.

Règles V1 :

- `BingoRule` reçoit explicitement un seuil Bingo en kg. L'alerte Bingo se
  déclenche lorsque le carburant est inférieur ou égal au seuil. Les seuils
  optionnels de carburant requis au retour, de débit maximal et de chute
  brutale sont également configurés par l'appelant; le débit et la chute
  nécessitent des données valides.
- `ConfigEnvelopeRule` compare les mesures disponibles aux limites fournies
  dans `FlightEnvelope`. Les dépassements de vitesse train/aérofreins sont
  signalés uniquement lorsque la configuration concernée est active et que la
  vitesse dépasse strictement sa limite. Une mesure ou une limite absente ne
  produit pas d'alerte.

Le cadrage des objectifs métier et des prochaines règles composables est dans
[dss-rules-roadmap.md](./dss-rules-roadmap.md); il ne constitue pas une
implémentation de règles tactiques.

Chaque alerte expose un code, une priorité, une sévérité et une justification
lisible. L'Event Bus distribue les événements de façon synchrone aux abonnés
enregistrés pour leur type ou un type de base. Les erreurs des callbacks sont
propagées à l'émetteur; le bus ne les masque pas.

## Dépendances des couches

Les dépendances autorisées sont :

```text
telemetry ──> dss.models
ui ─────────> dss.models / dss.event_bus
app ────────> telemetry / dss / ui
tests ──────> app / telemetry / dss / ui
```

- `src/dss/` ne doit importer ni `src/telemetry/` ni `src/ui/`, et ne réalise
  aucune E/S réseau, fichier ou interface.
- `src/telemetry/` adapte l'entrée externe vers les modèles DSS; aucune règle
  métier n'y réside.
- `src/ui/` consomme les événements et modèles de sortie DSS uniquement; le
  parsing des trames et les décisions aéronautiques n'y résident pas.
- `src/app/` est le point de composition et peut importer `telemetry`, `dss`
  et `ui`; les couches internes ne doivent pas importer `app`. Le CLI est un
  adaptateur d'entrée vers `SessionRunner`, il ne duplique ni parsing ni règles.

## Restitution UI

`ConsoleRecommendationPresenter` s'abonne au type `Recommendation` (et reçoit
ainsi aussi les instances `Alert`). Chaque ligne JSON contient l'événement, le
code, la priorité, la sévérité, le message et la justification. Le présentateur
supprime les répétitions d'un même code pendant cinq secondes par défaut; une
augmentation de priorité est restituée immédiatement. Sa durée est
configurable et son abonnement peut être fermé explicitement.

`LevelOnePresenter` partage cette déduplication et publie des vues JSON Lines
triées par priorité, bornées par `runtime.max_recommendations`. Il expose
également un `LevelOneView` immuable à un renderer modulaire, ce qui permet un
adaptateur de fenêtre compagnon testé sans toolkit graphique. L'âge dérivé de
`Recommendation.created_at` ne signale pas l'âge des données télémétriques.
Faute d'événement de résolution ou d'expiration dans le modèle V1, aucune
expiration automatique n'est appliquée.

Le cadrage du bandeau de niveau 1, de ses informations disponibles, de ses
limites V1 et des pistes niveaux 2/3 est décrit dans
[ui-levels.md](./ui-levels.md). La validation DCS du script Export Lua de
départ et son périmètre de test hors DCS sont cadrés dans
[dcs-export.md](./dcs-export.md).

## Stratégie de test

- `tests/unit/` vérifie les modèles, les limites inclusives/exclusives des
  règles, les cas sans historique, la priorisation et le comportement du bus.
  Ces tests ne nécessitent ni DCS ni réseau; les quelques tests d'import/config
  utilisent uniquement les sources du dépôt et des fichiers temporaires.
- `tests/integration/` utilise des fixtures JSON/JSONL pour valider le parsing,
  les trames incomplètes ou corrompues, le passage par le moteur et le bus. Le
  récepteur UDP est exercé sur l'interface loopback.
- `tests/e2e/` rejoue des traces JSONL à travers télémétrie, moteur, bus et
  présentateur, et exerce le CLI live par UDP loopback avec arrêt injecté. Les
  scénarios replay couvrent la descente carburant jusqu'au Bingo, le train
  oublié (et le cas correct sans faux positif), ainsi qu'une perte de
  télémétrie suivie d'une reprise.

Commandes usuelles :

```text
pytest tests/unit/
pytest tests/integration/
pytest tests/e2e/
pytest
ruff check .
```

Les décisions structurantes sont consignées dans [ADR-0001](./adr/0001-hexagonal-architecture.md),
[ADR-0002](./adr/0002-snapshots-immutables-et-moteur-de-regles.md),
[ADR-0003](./adr/0003-rejeu-jsonl-hors-dcs.md) et
[ADR-0004](./adr/0004-cli-entrypoint-et-configuration.md).

## Limites connues et suites post-V1

- **Connexion DCS** : `scripts/dcs/Export.lua` est un script de départ, pas une
  intégration validée. La disponibilité des getters, les unités et les
  conversions doivent être confirmées dans la version DCS et l'appareil
  ciblés. Les tests utilisent une fixture simulée et ne lancent ni Lua ni DCS.
- **Règles et seuils** : Bingo et enveloppe sont configurables, mais aucun
  seuil ni limite n'est certifié ou implicite. L'exporteur n'émet pas encore
  le débit carburant, le facteur de charge, les états train/aérofreins ou une
  enveloppe faute de sources vérifiées.
- **Interface** : le niveau 1 V1 est un flux structuré headless, pas un
  overlay graphique. Le modèle ne représente ni l'état live/fraîcheur de la
  télémétrie ni le cycle apparition/résolution d'une recommandation; aucune
  expiration automatique n'est appliquée.
- **Suites post-V1** : valider l'export en mission et conserver des traces
  JSONL vérifiées; ajouter uniquement les champs DCS dont la source et les
  unités auront été confirmées; définir les événements d'état/résolution
  avant d'introduire une expiration; concevoir ensuite un adaptateur graphique
  compagnon et les niveaux 2/3.
