# Architecture du système — DSS_M2000c

## Vue d'ensemble

Le système sépare strictement :
1. **L'acquisition (`src/telemetry/`)** : lit les données issues de DCS World via un adaptateur d'entrée et les normalise en événements ou snapshots.
2. **Le cœur métier (`src/dss/`)** : maintient l'état courant du Mirage 2000C et exécute les règles de décision sans dépendre du réseau ni de l'interface.
3. **La restitution (`src/ui/`)** : reçoit les recommandations priorisées via un bus d'événements et les présente au pilote.

## Flux de données

1. DCS World émet la télémétrie vers l'adaptateur `telemetry`.
2. L'adaptateur valide et convertit la donnée brute en `FlightSnapshot`.
3. Le moteur `dss` exécute les règles enregistrées sur ce `FlightSnapshot`.
4. Les recommandations générées sont publiées sur le bus d'événements vers `ui`.

## Règles de dépendance

- `src/dss/` ne doit importer ni `src/telemetry/` ni `src/ui/`.
- `src/ui/` consomme uniquement les modèles de sortie et événements du `dss`.
- `src/telemetry/` produit uniquement des structures d'entrée normalisées.