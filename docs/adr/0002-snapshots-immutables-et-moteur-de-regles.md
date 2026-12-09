# ADR-0002 : Snapshots immuables et moteur de règles

- **Statut** : Accepté
- **Date** : 2026-12-09

## Contexte

Les règles DSS doivent produire des décisions explicables et reproductibles
pour chaque état observé. Les entrées DCS peuvent être incomplètes, et les
règles de consommation peuvent nécessiter les observations antérieures.

## Décision

- Représenter l'état par `FlightSnapshot` et `FlightEnvelope`, des dataclasses
  immuables et typées. Les unités sont indiquées dans les noms de champs.
- Représenter une mesure indisponible par `None`; les nombres non finis sont
  normalisés en valeur inconnue.
- Définir les règles par le protocole `Rule.evaluate(snapshot, history)`.
  L'historique est fourni explicitement, dans l'ordre chronologique, et borné
  par `RuleEngine` à huit snapshots par défaut.
- Garder les règles déterministes et indépendantes. La V1 comprend
  `BingoRule` et `ConfigEnvelopeRule`.
- Configurer les seuils carburant à la construction de `BingoRule` et fournir
  les limites aéronautiques via `FlightEnvelope`; ne pas inventer de limites
  spécifiques à l'appareil.
- Trier les recommandations par priorité stable et en retourner au plus cinq
  par défaut. Chaque alerte produite comprend une justification.

## Conséquences

- Un même snapshot, historique et configuration donnent les mêmes
  recommandations, sans état caché dans le moteur.
- L'appelant reste responsable de conserver et transmettre l'historique.
- Une donnée ou une limite absente ne permet pas à la règle correspondante de
  conclure à un dépassement; elle ne produit donc pas d'alerte sur cette
  mesure.
- Les seuils configurables doivent être validés par le déploiement qui les
  fournit; les valeurs d'exemple dans les tests ne sont pas des limites
  aéronautiques certifiées.
