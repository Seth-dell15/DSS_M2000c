# Stratégie de tests — DSS_M2000c

## Objectif

Garantir que toutes les règles du Decision Support System (DSS) Mirage 2000C sont fiables, reproductibles et testables **sans lancer DCS World**.

## Pyramide des tests

### 1. Tests unitaires (`tests/unit/`)
- **Cible** : règles métier (`BingoRule`, `ConfigEnvelopeRule`), modèles
  immuables, calcul de débit à partir de snapshots et priorisation.
- **Contraintes** : pas de réseau ni DCS; les tests utilisent des entrées
  synthétiques ou temporaires et restent adaptés à une exécution rapide.
- **Cas couverts** : immutabilité, valeurs `None`/NaN, première trame sans
  historique, seuil Bingo inclusif, seuils de débit/chute, limites de
  configuration exactes et priorisation stable.

### 2. Tests d'intégration (`tests/integration/`)
- **Cible** : parsing JSON et JSONL, normalisation en `FlightSnapshot`,
  exécution des règles et émission sur l'Event Bus.
- **Données** : fixtures valides, incomplètes et malformées; un test UDP
  utilise l'interface loopback.
- **Vérifications** : poursuite après trame corrompue, conservation des erreurs
  de rejeu, cohérence des types et ordre de priorité des recommandations.

### 3. Tests de bout en bout / E2E (`tests/e2e/`)
- **Cible** : rejeu hors ligne de traces `.jsonl` à travers télémétrie,
  moteur, Event Bus, présentateur console ou sortie niveau 1; exercice du CLI
  live avec UDP loopback et arrêt injecté.
- **Scénarios V1** :
  1. Descente carburant jusqu'au seuil Bingo et suppression des répétitions.
  2. Décollage avec train oublié (alerte au dépassement configuré), comparé à
     une rentrée correcte sans fausse alerte.
  3. Ligne de télémétrie corrompue, puis reprise et émission normale d'une
     alerte Bingo.
- Aucun scénario E2E ne lance DCS World.

## Commandes d'exécution (`pytest`)

- Tous les tests : `pytest`
- Uniquement les tests unitaires : `pytest tests/unit/`
- Intégration : `pytest tests/integration/`
- E2E : `pytest tests/e2e/`