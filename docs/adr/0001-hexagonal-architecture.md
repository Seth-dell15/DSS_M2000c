# ADR-0001 : Architecture Hexagonale orientée événements

- **Statut** : Accepté
- **Date** : 2026-12-08

## Contexte

Un mod DSS pour Mirage 2000C sur DCS World doit traiter une télémétrie continue tout en restant maintenable et testable sans lancer le simulateur. De plus, le code est produit avec GitHub Copilot.

## Décision

Adopter une **Architecture Hexagonale (Ports & Adapters)** orientée événements avec trois zones principales : `telemetry`, `dss` et `ui`.

## Conséquences

- **Avantages** : forte testabilité unitaire et par rejeu, isolation des changements liés à DCS ou à l'UI, frontières claires pour Copilot.
- **Inconvénients** : davantage de structures/interfaces intermédiaires au démarrage du projet.