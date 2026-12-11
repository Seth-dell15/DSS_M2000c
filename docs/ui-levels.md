# Cadrage UI — niveaux de restitution

## Objectifs

La restitution doit réduire la charge mentale du pilote : une recommandation
doit être comprise rapidement, sans demander de lire un long texte ni masquer
les informations essentielles du cockpit. La priorité doit être perceptible
immédiatement et les informations secondaires rester accessibles sans
surcharger l'affichage.

Ce document cadre les attendus UI. **La V1 fournit le présentateur console
JSON Lines par défaut** (`ConsoleRecommendationPresenter`) et un présentateur
structuré de niveau 1 sans dépendance graphique (`LevelOnePresenter`). Celui-ci
produit des données compactes pour une fenêtre compagnon ou un adaptateur
overlay; il ne constitue pas lui-même une fenêtre graphique.

### Rendu niveau 1 disponible en V1

Sélectionner le rendu structuré avec `--presentation level1`, ou définir
`runtime.presentation` à `"level1"` dans la configuration JSON. Le défaut
reste `"console"` et conserve le flux JSON Lines habituel. Chaque mise à jour
niveau 1 est une ligne JSON avec `event: "level1.update"`,
`position: "top-left"` et une liste de recommandations triées par priorité.
Chaque carte fournit priorité, sévérité si disponible, code, message,
justification, `created_at`, `age_seconds` et un marqueur de fraîcheur. Un
adaptateur compagnon peut aussi consommer le `LevelOneView` immuable via un
renderer implémentant le protocole `LevelOneRenderer`.

Le niveau 1 partage la déduplication par code du présentateur console; une
hausse de priorité est publiée immédiatement. La liste est bornée par
`runtime.max_recommendations`. Le modèle V1 ne fournit aucun événement de
résolution ou d'expiration : le présentateur ne suppose pas qu'une
recommandation est toujours active et ne l'efface pas après un délai inventé.
Il expose les dernières recommandations reçues pendant la session et l'âge
d'un `created_at` connu. `freshness: "dated"` signifie seulement que la
recommandation est horodatée; `"unknown"` indique l'absence de date et
`"future_timestamp"` peut signaler un décalage d'horloge. Ces états ne
décrivent pas la fraîcheur télémétrique ni l'état de connexion. L'âge est
recalculé à chaque lecture de la vue; aucun timer ni toolkit graphique n'est
démarré.

## Niveau 1 — bandeau / carte compacte

### Présentation attendue

Le niveau 1 est un bandeau ou une carte compacte, positionné en haut à gauche
par défaut. Il reste dans une zone périphérique et n'occupe qu'une faible
surface. Les dimensions et le placement devraient pouvoir être réglés par
l'utilisateur afin de s'adapter à sa résolution, à son cockpit et aux autres
overlays. L'adaptateur graphique et les réglages de dimensions restent à
fournir; le rendu V1 donne seulement l'ancrage et les données typées.

La cible privilégie une recommandation à la fois, la plus prioritaire. Si
plusieurs recommandations doivent rester visibles, elles sont triées par
`Priority` (CRITICAL, HIGH, NORMAL, LOW), dans la limite configurée, sans
défilement automatique ni empilement illimité. En V1, l'ensemble reçu ne
représente pas formellement des recommandations « actives » : faute
d'événement de résolution, les cartes sont les dernières recommandations
reçues, bornées par priorité.

### Données affichées

Le consommateur UI s'abonne aux `Recommendation` de l'Event Bus; `Alert` est
reçu comme une recommandation. Les données de modèle V1 sont :

- **Priorité** : toujours présente (`Recommendation.priority`).
- **Sévérité** : disponible pour `Alert` (`Alert.severity`); afficher « non
  spécifiée » pour une recommandation sans sévérité au lieu d'en inférer une.
- **Identifiant** : `Recommendation.code`, pour reconnaître l'alerte et
  faciliter sa déduplication.
- **Message court** : `Recommendation.message`, comme texte principal.
- **Justification / donnée utile** : `Recommendation.rationale` peut fournir
  la raison et la mesure avec unité produites par la règle. Elle est
  secondaire, afin de garder la carte concise.
- **Fraîcheur de la recommandation** : `created_at`, lorsqu'il est défini.
  Cette date décrit la création de la recommandation; elle ne prouve pas à
  elle seule que la télémétrie est encore fraîche.

Le modèle V1 ne possède pas de champ structuré tel qu'une mesure, son unité,
un âge de trame ou un état de connexion. L'UI ne doit donc pas extraire des
valeurs en parsant le texte du message ou de la justification. Pour afficher
une valeur séparée et typée, il faudra faire évoluer le modèle DSS avec un
contexte explicite (valeur, unité, éventuellement mesure observée). Pour
afficher « live / données anciennes / perdues », il faudra également fournir
un état de télémétrie horodaté via un événement ou un port de présentation.
Jusqu'à cette évolution, l'état absent doit être affiché comme inconnu et ne
doit pas être présenté comme un statut live.

### Déduplication et changements d'état

La V1 s'appuie sur le comportement existant du présentateur console :

- les répétitions d'un même `code` sont supprimées pendant cinq secondes par
  défaut;
- une hausse de priorité est restituée immédiatement;
- la durée est configurable (`runtime.presenter_deduplication_seconds`).

Un adaptateur graphique doit conserver ce comportement ou le rendre plus
strict, jamais faire clignoter une recommandation répétée. Une évolution
pourra distinguer explicitement apparition, maintien, résolution et
réapparition d'une recommandation; ces états ne sont pas encore modélisés dans
la V1.

### Non-intrusion et lisibilité

- Ne pas masquer les instruments, commandes ou repères nécessaires au pilotage;
  conserver une marge de placement configurable.
- Ne pas déplacer ni redimensionner automatiquement des éléments du cockpit.
- Éviter les animations répétées, le clignotement, le son par défaut et les
  changements de position inattendus.
- Utiliser texte, libellé et hiérarchie visuelle en plus de la couleur; ne pas
  transmettre la priorité par la couleur seule.
- Garder un contraste lisible et un texte concis; réserver les détails à une
  action explicite ou à un écran secondaire.
- Ne pas transformer une donnée absente, périmée ou inconnue en valeur
  estimée présentée comme certaine.
- Respecter la priorité et la limite de recommandations définies par le DSS;
  l'UI présente les décisions, elle ne les recalcule pas.

## Évolutions possibles

- **Niveau 2 — détails contextuels** : vue développée à la demande montrant la
  justification complète, les mesures structurées, l'horodatage et les
  recommandations actives triées. La logique reste côté DSS; l'UI ne fait que
  présenter le contexte fourni.
- **Niveau 3 — compagnon / historique** : vue compagnon séparée pour
  l'historique de vol, l'évolution des mesures, les états résolus et la
  configuration. Elle peut compléter le bandeau sans imposer ces informations
  dans le champ de vision principal.

Ces niveaux sont des pistes, pas des capacités incluses dans la V1.
