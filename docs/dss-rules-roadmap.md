# Cadrage métier et feuille de route des règles DSS

## Objectif

Faire évoluer le cœur DSS pour aider le pilote à comprendre ce qui compte
maintenant, sans transformer le système en flux d'alertes ni en pilote
automatique. Cette feuille de route décrit les objectifs et les étapes de
conception; elle n'ajoute pas de règles métier à la V1.

Le DSS formule des recommandations explicables à partir d'observations
disponibles et de seuils explicitement fournis. Il ne commande pas l'appareil,
ne remplace pas le jugement du pilote et ne présente aucune limite illustrative
comme une donnée certifiée.

## Objectifs métier

### Réduire la charge mentale

- **Limiter le bruit** : privilégier les événements nouveaux, significatifs
  ou dont la priorité augmente; éviter de répéter la même recommandation à
  chaque snapshot.
- **Trier par urgence et conséquence** : conserver un ordre cohérent entre
  priorités, limiter le nombre de recommandations restituées et ne pas laisser
  une alerte informative masquer une situation critique.
- **Rester pertinent** : une recommandation doit être liée à l'état observé,
  à la phase de vol si celle-ci est explicitement connue, et à des données
  suffisamment récentes et valides.
- **Expliquer sans surcharger** : fournir un code, une priorité et une
  justification courte; réserver les détails et les tendances aux vues
  secondaires.
- **Rendre l'incertitude visible** : une donnée absente, périmée ou incohérente
  ne doit pas devenir une certitude par défaut. La règle peut s'abstenir
  lorsqu'il manque les préconditions nécessaires.

La V1 trie les recommandations par priorité, limite leur nombre dans
`RuleEngine` et déduplique leur présentation par code. Une évolution devra
éviter de dupliquer ces responsabilités entre règles, moteur et UI; la règle
émet une décision explicable, le moteur l'ordonne, et l'adaptateur la présente.

### Adapter l'évaluation au contexte

Le contexte utile peut comprendre :

- l'état avion normalisé du `FlightSnapshot` : carburant, débit mesuré ou
  estimé, vitesses, altitude, vitesse verticale, attitude, facteur de charge
  lorsqu'il est disponible, train et aérofreins;
- les limites présentes dans le `FlightEnvelope`, qui sont fournies par la
  configuration ou l'entrée et non inventées par une règle;
- une chronologie d'observations valides, ordonnées et bornées, nécessaire
  aux tendances et aux comparaisons entre snapshots;
- une phase ou situation explicitement déterminée et sa provenance, si une
  future fonctionnalité en a besoin.

Le cœur ne doit pas inférer un contexte tactique à partir de champs qui ne
l'établissent pas. La V1 ne représente pas encore de phase de vol, mission,
menace, état d'armement, règle d'engagement ou disponibilité d'un terrain de
retour. Ajouter ces notions exige un contrat typé, une source validée et un
traitement explicite des valeurs inconnues.

### Délimiter l'aide tactique

Le DSS peut raisonnablement évaluer, sous réserve de données et de paramètres
validés :

- le carburant observé et sa tendance, un seuil Bingo configuré, un débit
  mesuré ou estimé, et une réserve de retour configurée;
- l'écart de mesures disponibles par rapport à une enveloppe fournie;
- des indicateurs de gestion d'énergie ou de configuration, après définition
  du modèle, des unités, des préconditions et des seuils associés.

La règle V1 `return_fuel_required_kg` est un seuil configuré; elle ne calcule
pas la route, le vent, la consommation future ni la faisabilité réelle d'un
retour. Ne pas l'interpréter comme un calcul de navigation ou une garantie de
RTB.

Évaluer « poursuivre l'engagement, se repositionner, rompre ou RTB » demanderait
un contexte de mission fiable : objectifs et phase, menace, géométrie,
ressources disponibles, contraintes et règles applicables. Ces données ne sont
pas présentes dans les snapshots V1. Sans contrat et validation adaptés, le
DSS doit s'abstenir de produire ces recommandations plutôt que d'inventer une
situation ou une politique d'engagement.

## Structuration de la décision

Ne pas figer à ce stade un arbre de décision unique. La forme doit suivre le
problème et rester testable :

1. **Règles composables** pour des conditions locales, indépendantes et
   explicables, par exemple un dépassement de limite configurée.
2. **Évaluation d'état** si plusieurs mesures doivent être interprétées
   ensemble. Les faits ou états intermédiaires doivent être typés, déterministes
   et distingués des recommandations.
3. **Sélection contextuelle** lorsque la phase ou la mission modifie la
   pertinence. Le contexte doit être explicite; une stratégie ou un arbre
   lisible pourra sélectionner les règles applicables sans remplacer les
   évaluateurs par un grand bloc conditionnel.
4. **Priorisation commune** après évaluation, avec règles documentées pour
   conflits, répétitions et plafond de recommandations.

L'interface V1 existante est `Rule.evaluate(snapshot, history)`, qui retourne
des recommandations; `RuleEngine` fournit l'historique récent, valide les
types, trie les priorités et applique un plafond. La maintenir pour les règles
simples. Si le besoin d'états intermédiaires ou de contexte devient concret,
proposer une évolution minimale des modèles/protocoles et la justifier par des
scénarios avant d'introduire une abstraction.

## Plan incrémental d'implémentation

Le plan cible les règles dans `src/dss/rules.py` et leurs modèles/configurations
directement nécessaires. Aucun seuil aéronautique ou tactique n'est proposé
ici : chaque seuil futur devra être obligatoire ou explicitement optionnel,
configuré à l'extérieur du cœur et accompagné de sa source/validation.

### Étape 0 — Spécifier les scénarios et les préconditions

- Établir pour chaque recommandation le problème pilote visé, les champs
  nécessaires, les unités, la priorité, la sévérité, le message et les cas où
  la règle s'abstient.
- Distinguer une alerte de limite, une tendance et une suggestion tactique.
- Décrire les valeurs absentes, la première trame, les timestamps non
  croissants, les données périmées, les changements de contexte et les
  ravitaillements.
- N'accepter aucun seuil par défaut non validé; enregistrer les hypothèses
  ouvertes et leurs sources attendues.

**Validation** : scénarios lisibles et exemples synthétiques sans nouvelles
limites présentées comme réelles.

### Étape 1 — Consolider la priorisation et le bruit

- Documenter les codes, niveaux de priorité/sévérité et les conséquences de
  chaque règle; préserver le tri stable de `RuleEngine`.
- Vérifier le comportement avec plusieurs règles simultanées, le plafond de
  recommandations, les répétitions et l'escalade de priorité.
- Ne pas ajouter de résolution/expiration tant que le cycle de vie n'est pas
  modélisé et partagé par les consommateurs.

**Validation** : tests unitaires déterministes sur collisions, priorités,
plafond et absence de recommandation en entrée incomplète.

### Étape 2 — Développer le suivi carburant/autonomie

- Compléter `BingoRule` uniquement avec des indicateurs dont les unités et
  hypothèses sont explicites : débit mesuré ou estimation depuis historique,
  tendance et réserve de retour fournie.
- Séparer les observations (débit, baisse) de l'interprétation (seuils et
  recommandations) et traiter explicitement les ravitaillements et les trous
  de télémétrie.
- Ne pas calculer une « autonomie restante » ou une faisabilité RTB sans
  modèle documenté et entrées suffisantes.

**Validation** : tests aux limites exactes, première trame, historique
incomplet, ravitaillement, chronologie invalide et seuil désactivé.

### Étape 3 — Ajouter une évaluation énergie/enveloppe

- Faire l'inventaire des champs réellement disponibles et fiables avant
  d'introduire une nouvelle règle énergie.
- Spécifier quels indicateurs sont des mesures, lesquels sont dérivés et
  quelles préconditions rendent le calcul valable.
- Comparer les indicateurs aux limites configurées; ne créer ni enveloppe ni
  marge universelle implicite.

**Validation** : tests de dimensions/unités, bornes configurées, données
manquantes/non finies et absence de dépendance à l'acquisition ou à l'UI.

### Étape 4 — Introduire la phase/situation de vol explicitement

- Décider si la phase est fournie par une source validée ou dérivée d'un
  modèle DSS avec limites et confiance documentées.
- Si nécessaire, ajouter un contexte immuable et typé; ne pas lire de fichier,
  réseau, mission DCS ou interface dans `src/dss/`.
- Utiliser le contexte pour choisir/prioriser des règles composables, avec un
  état inconnu explicite et sans supposer la phase.

**Validation** : mêmes snapshots et contexte donnent la même décision;
transitions, phase inconnue et retours en arrière sont couverts.

### Étape 5 — Étudier les recommandations tactiques

- Commencer par un modèle de scénarios et une analyse des entrées nécessaires,
  pas par une règle « engagement/repli » codée en dur.
- Vérifier les sources, la qualité, la fraîcheur et les responsabilités de
  chaque donnée de mission, menace ou ressource avant tout modèle décisionnel.
- Choisir ensuite entre évaluateurs composables, états intermédiaires et
  sélection par stratégie/arbre selon les cas; garder chaque justification
  traçable et les seuils injectés.
- Maintenir une sortie de conseil seulement; aucune commande automatique ni
  affirmation de sécurité/efficacité garantie.

**Validation** : scénarios déterministes en rejeu, cas d'incertitude et
contradiction, revue métier des hypothèses et des conséquences.

## Contraintes d'architecture et de test

- `src/dss/` reste pur : aucune dépendance vers `telemetry`, `ui`, `app`, réseau,
  système de fichiers, horloge système ou API DCS.
- Une règle doit être isolée, déterministe, explicable et sans état caché;
  configuration et historique lui sont transmis explicitement.
- N'ajouter les champs de contexte qu'au modèle typé approprié; l'adaptateur
  normalise les entrées, mais ne porte aucune règle métier.
- Pour chaque règle : tests unitaires de seuil exact et cas limites, puis
  intégration/rejeu si le flux d'entrée ou la priorisation est concerné.
- Les données simulées et valeurs de configuration de test sont clairement
  identifiées comme telles; elles ne certifient pas un seuil opérationnel.

Cette feuille de route est un cadrage évolutif. Chaque étape doit faire l'objet
d'un lot testable et d'une validation métier avant la suivante.
