# Stratégie de tests — DSS_M2000c

## Objectif

Garantir que toutes les règles du Decision Support System (DSS) Mirage 2000C sont fiables, reproductibles et testables **sans lancer DCS World**.

## Pyramide des tests

### 1. Tests unitaires (`tests/unit/`)
- **Cible** : règles métier individuelles (`BingoRule`, `ConfigEnvelopeRule`), modèles `FlightSnapshot`, calculs aéronautiques et priorisation.
- **Contraintes** : aucun accès réseau, aucun fichier externe, exécution en moins de 2 secondes.
- **Cas couverts** :
  - Cas nominaux (croisière, approche, consommation stable).
  - Seuils critiques (atteinte exacte du Bingo, dépassement vitesse train/aérofreins).
  - Cas limites (valeurs nulles, NaN, chute brutale de carburant, première trame sans historique).

### 2. Tests d'intégration (`tests/integration/`)
- **Cible** : chaînage complet entre `src/telemetry/` et `src/dss/` (réception trame JSON -> parsing -> `FlightSnapshot` -> exécution des règles -> émission sur l'Event Bus).
- **Données** : fixtures JSON représentant des trames DCS valides, incomplètes ou malformées.
- **Vérifications** : tolérance aux paquets corrompus, ordre de priorité des alertes émises, cohérence des types.

### 3. Tests de bout en bout / E2E (`tests/e2e/`)
- **Cible** : simulation d'un vol complet via le rejeu de traces enregistrées (`.jsonl`) traversant tout le pipeline jusqu'à la sortie UI.
- **Scénarios types V1** :
  1. Vol normal avec descente progressive du carburant jusqu'à l'alerte Bingo.
  2. Séquence décollage -> rentrée train -> accélération avec alerte si train oublié.
  3. Perte temporaire de télémétrie suivie d'une reprise propre.

## Commandes d'exécution (`pytest`)

- Tous les tests : `pytest`
- Uniquement les tests unitaires : `pytest tests/unit`
- Intégration : `pytest tests/integration`
- E2E : `pytest tests/e2e`