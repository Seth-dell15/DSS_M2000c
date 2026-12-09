# ADR-0001 : Architecture hexagonale et Event Bus interne

- **Statut** : Accepté
- **Date** : 2026-12-09

## Contexte

Le DSS doit isoler le protocole d'entrée DCS et les sorties destinées au pilote
du cœur de décision. La V1 doit également pouvoir distribuer snapshots et
recommandations aux consommateurs sans introduire de dépendance de l'UI dans
les règles métier.

## Décision

Adopter une architecture hexagonale organisée en trois couches :

- `src/telemetry/` adapte l'entrée UDP/JSON ou le rejeu JSONL en modèles
  `FlightSnapshot`.
- `src/dss/` contient les modèles, règles, moteur de règles et bus
  d'événements. Il ne dépend pas de la télémétrie ni de l'UI.
- `src/ui/` s'abonne aux événements et modèles de sortie DSS; il ne parse pas
  les trames et ne prend pas de décision aéronautique.

L'Event Bus V1 est interne au processus et synchrone. Les abonnés s'inscrivent
par type d'événement; un événement peut aussi être distribué aux abonnés d'un
type de base. Le bus ne réalise aucun transport réseau ni persistance.

## Conséquences

- Les adaptateurs peuvent évoluer sans déplacer les règles métier.
- Les tests peuvent remplacer l'entrée DCS par des snapshots rejoués et
  remplacer l'affichage par un flux console capturé.
- La composition des adaptateurs et l'ordre de publication restent sous la
  responsabilité de l'appelant; aucun broker ou processus de démarrage n'est
  fourni en V1.
- Les callbacks sont exécutés dans le thread de publication. Une exception
  d'abonné est propagée à l'émetteur et doit être traitée par l'appelant.
