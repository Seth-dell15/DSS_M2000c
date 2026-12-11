# ADR-0001 : Architecture hexagonale et Event Bus interne

- **Statut** : Accepté
- **Date** : 2026-12-09

## Contexte

Le DSS doit isoler le protocole d'entrée DCS et les sorties destinées au pilote
du cœur de décision. La V1 doit également pouvoir distribuer snapshots et
recommandations aux consommateurs sans introduire de dépendance de l'UI dans
les règles métier.

## Décision

Adopter une architecture hexagonale avec des adaptateurs et une couche
d'assemblage applicative :

- `src/telemetry/` adapte l'entrée UDP/JSON ou le rejeu JSONL en modèles
  `FlightSnapshot`.
- `src/dss/` contient les modèles, règles, moteur de règles et bus
  d'événements. Il ne dépend pas de la télémétrie ni de l'UI.
- `src/ui/` s'abonne aux événements et modèles de sortie DSS; il ne parse pas
  les trames et ne prend pas de décision aéronautique.
- `src/app/` assemble les adaptateurs, le DSS et le présentateur pour les
  modes live UDP et rejeu; les couches internes ne dépendent pas de `app`.

L'Event Bus V1 est interne au processus et synchrone. Les abonnés s'inscrivent
par type d'événement; un événement peut aussi être distribué aux abonnés d'un
type de base. Le bus ne réalise aucun transport réseau ni persistance.

## Conséquences

- Les adaptateurs peuvent évoluer sans déplacer les règles métier.
- Les tests peuvent remplacer l'entrée DCS par des snapshots rejoués et
  remplacer l'affichage par un flux console capturé.
- `SessionRunner` et `python -m app.cli` fournissent le point de composition
  V1; aucun broker externe n'est introduit.
- Les callbacks sont exécutés dans le thread de publication. Une exception
  d'abonné est propagée à l'émetteur et doit être traitée par l'appelant.
