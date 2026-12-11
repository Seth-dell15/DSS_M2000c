# ADR-0004 : Point d'entrée CLI et configuration JSON

- **Statut** : Accepté
- **Date** : 2026-12-10

## Contexte

Les composants d'entrée, de décision et de restitution existent séparément.
Il faut un point d'assemblage exécutable pour lancer une session live UDP ou
rejouer une trace sans réimplémenter le parsing ou les règles DSS. Les seuils
et limites aéronautiques ne doivent pas être implicites ni inventés par
l'application.

## Décision

- Fournir `python -m app.cli` via `src/app/cli.py`, avec les sous-commandes
  `live` et `replay`. Le CLI charge la configuration, applique les surcharges
  autorisées et délègue toute exécution à `SessionRunner`.
- Garder `src/app/` comme couche d'assemblage pouvant dépendre de
  `telemetry`, `dss` et `ui`. Aucune de ces couches internes ne dépend de
  `app`; ni parsing brut ni logique métier ne sont ajoutés au CLI.
- Utiliser un fichier de configuration JSON validé strictement. `network` et
  `fuel_rule` sont requis; `bingo_fuel_kg` est obligatoire. L'enveloppe de vol
  est optionnelle et ne reçoit aucune valeur par défaut. Les paramètres
  d'historique, de nombre maximal de recommandations, de déduplication et de
  présentation (`console` par défaut, `level1` en option) possèdent des
  valeurs par défaut documentées.
- Ne pas ajouter de support YAML tant qu'aucune dépendance YAML n'est déclarée.
- Réserver stdout aux recommandations JSON Lines et écrire diagnostics et
  erreurs sur stderr. Le mode niveau 1 émet des vues JSON Lines structurées;
  le mode console existant reste le défaut.
- Déclarer le layout `src/` dans `pyproject.toml` et installer le projet en
  mode editable pour permettre l'exécution du module depuis le checkout.

## Conséquences

- Les modes live et replay partagent le même chargement de configuration,
  moteur DSS et Event Bus, puis sélectionnent le présentateur configuré.
- Les tests peuvent appeler `main([...])` et injecter un événement d'arrêt
  pour valider l'écoute UDP sans DCS World.
- Les erreurs d'arguments sont gérées par argparse; les erreurs de
  configuration ou d'exécution retournent un code non nul.
- Les valeurs de `docs/examples/config.example.json` sont uniquement
  illustratives et non certifiées; elles ne constituent pas des limites
  aéronautiques approuvées.
