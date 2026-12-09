# ADR-0003 : Rejeu JSONL pour les tests hors DCS

- **Statut** : Accepté
- **Date** : 2026-12-09

## Contexte

Les règles et la restitution doivent être validées sans lancer DCS World. Les
tests doivent aussi pouvoir reproduire les entrées incomplètes ou corrompues,
notamment une perte temporaire de télémétrie.

## Décision

- Utiliser un contrat JSON versionné commun à l'entrée UDP et aux traces JSONL.
  Chaque ligne non vide contient une trame; le timestamp et la version du
  schéma sont obligatoires.
- `replay_jsonl(path)` utilise le même parseur que l'adaptateur UDP et retourne
  les snapshots valides ainsi que les erreurs identifiées par numéro de ligne.
- Ignorer une ligne invalide sans interrompre le traitement des suivantes.
- Faire traverser les snapshots valides par le moteur, l'Event Bus et le
  présentateur dans les tests E2E.

Le rejeu V1 est une lecture hors ligne en mémoire : il ne reproduit pas le
timing réseau et ne nécessite ni DCS World ni Export Lua.

## Conséquences

- Les traces JSONL sont des fixtures reproductibles et versionnables.
- Le même adaptateur de parsing est exercé en intégration et en rejeu E2E.
- Les erreurs de capture restent visibles dans `ReplayResult.issues` sans
  transformer une trame corrompue en état de vol plausible.
- Les tests ne valident pas le comportement d'un Export Lua réel ni les
  caractéristiques temporelles du transport UDP.
