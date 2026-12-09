# Architecture V1 — DSS_M2000c

## Périmètre

Le dépôt fournit les composants du pipeline et leurs adaptateurs, mais pas
encore un processus applicatif de démarrage qui les assemble pour un vol DCS.
Le câblage complet est exercé par les tests E2E; un appelant fournit les
seuils, les abonnements et l'historique des snapshots.

## Vue d'ensemble

Le système suit une architecture hexagonale (Ports & Adapters) :

- `src/telemetry/` est l'adaptateur d'entrée. Il reçoit des datagrammes UDP
  JSON, convertit les champs normalisés en `FlightSnapshot` et peut rejouer
  des traces JSONL. Il ne contient pas de règles de décision.
- `src/dss/` contient les modèles immuables, le moteur de règles, les règles
  de décision et l'Event Bus synchrone. Il ne dépend ni du réseau, ni des
  fichiers, ni de l'interface.
- `src/ui/` s'abonne aux recommandations DSS et les restitue. La V1 fournit
  un présentateur console JSON Lines; il ne reçoit pas les trames brutes et ne
  contient pas de logique aéronautique.

Les limites aéronautiques et seuils carburant sont fournis/configurés par
l'appelant. Le dépôt ne prétend pas intégrer un Export Lua DCS ni définir des
limites certifiées pour l'appareil.

## Flux de données

### Entrée UDP

1. Un émetteur DCS externe envoie un objet JSON UTF-8 par datagramme.
2. `DcsUdpReceiver` reçoit le datagramme; `parse_dcs_frame` vérifie le contrat
   versionné et construit un `FlightSnapshot`.
3. Un appelant transmet le snapshot au `RuleEngine` avec, si disponible,
   l'historique récent ordonné du plus ancien au plus récent.
4. Le moteur évalue les règles indépendamment, trie les recommandations par
   priorité et en renvoie au plus cinq par défaut.
5. L'appelant publie le snapshot et les recommandations sur l'Event Bus.
   `ConsoleRecommendationPresenter` consomme les recommandations et les écrit
   en JSON Lines.

Le contrat de trame et les unités sont décrits dans
[telemetry-contract.md](./telemetry-contract.md). Les champs optionnels absents
ou `null` restent inconnus. Les valeurs numériques non finies sont normalisées
en valeurs inconnues par les modèles. Une trame malformée est signalée; le
récepteur UDP la journalise (ou appelle `on_error`) puis peut recevoir les
datagrammes suivants.

### Rejeu hors DCS

`replay_jsonl(path)` utilise le même parseur que l'entrée UDP et retourne un
`ReplayResult` contenant les snapshots valides et les erreurs associées à
leurs numéros de ligne. Une ligne invalide n'empêche pas le traitement des
lignes suivantes. Les tests E2E enchaînent ces snapshots avec le moteur, le
bus et le présentateur sans lancer DCS World.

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

Chaque alerte expose un code, une priorité, une sévérité et une justification
lisible. L'Event Bus distribue les événements de façon synchrone aux abonnés
enregistrés pour leur type ou un type de base. Les erreurs des callbacks sont
propagées à l'émetteur; le bus ne les masque pas.

## Dépendances des couches

Les dépendances autorisées sont :

```text
telemetry ──> dss.models
ui ─────────> dss.models / dss.event_bus
tests ──────> telemetry / dss / ui
```

- `src/dss/` ne doit importer ni `src/telemetry/` ni `src/ui/`, et ne réalise
  aucune E/S réseau, fichier ou interface.
- `src/telemetry/` adapte l'entrée externe vers les modèles DSS; aucune règle
  métier n'y réside.
- `src/ui/` consomme les événements et modèles de sortie DSS uniquement; le
  parsing des trames et les décisions aéronautiques n'y résident pas.

## Restitution console

`ConsoleRecommendationPresenter` s'abonne au type `Recommendation` (et reçoit
ainsi aussi les instances `Alert`). Chaque ligne JSON contient l'événement, le
code, la priorité, la sévérité, le message et la justification. Le présentateur
supprime les répétitions d'un même code pendant cinq secondes par défaut; une
augmentation de priorité est restituée immédiatement. Sa durée est
configurable et son abonnement peut être fermé explicitement.

## Stratégie de test

- `tests/unit/` vérifie les modèles, les limites inclusives/exclusives des
  règles, les cas sans historique, la priorisation et le comportement du bus.
  Ces tests ne nécessitent ni DCS, ni réseau, ni fichiers de données.
- `tests/integration/` utilise des fixtures JSON/JSONL pour valider le parsing,
  les trames incomplètes ou corrompues, le passage par le moteur et le bus. Le
  récepteur UDP est exercé sur l'interface loopback.
- `tests/e2e/` rejoue des traces JSONL à travers télémétrie, moteur, bus et
  présentateur. Les scénarios couvrent la descente carburant jusqu'au Bingo,
  le train oublié (et le cas correct sans faux positif), ainsi qu'une perte de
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
[ADR-0002](./adr/0002-snapshots-immutables-et-moteur-de-regles.md) et
[ADR-0003](./adr/0003-rejeu-jsonl-hors-dcs.md).
