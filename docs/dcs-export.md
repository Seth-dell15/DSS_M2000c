# Connexion DCS World — principes et validation V1

## Périmètre actuel

Le dépôt contient le récepteur UDP (`DcsUdpReceiver`), le parseur du contrat
JSON et le rejeu hors ligne (`replay_jsonl`). **Il ne contient pas encore
d'`Export.lua` DCS** et ne revendique pas une validation dans DCS World.
L'émetteur décrit ici est un contrat d'intégration attendu, à réaliser et
valider séparément.

## Contrat et transport

L'émetteur doit produire un datagramme UDP local contenant un objet JSON UTF-8
conforme à [telemetry-contract.md](./telemetry-contract.md), en particulier
`schema_version: 1` et un `timestamp` ISO-8601. Chaque message doit être une
trame autonome; une trame perdue ne doit pas rendre les suivantes
ininterprétables. Le port et l'adresse de bind du récepteur sont configurés
dans la configuration applicative ou surchargés par le CLI.

Les champs connus comprennent les mesures de carburant (`fuel_kg`,
`fuel_flow_kg_per_hour`), vitesse (km/h), Mach, altitude (m), vitesse
verticale (m/s), facteur de charge, attitude, état du train et des
aérofreins, ainsi qu'une `flight_envelope` optionnelle. Les unités, noms et
types doivent suivre le contrat; aucune limite de vol certifiée ne doit être
inventée par l'émetteur.

## Principes de conception pour `Export.lua`

Le futur adaptateur DCS doit rester un pont de télémétrie léger :

- Lire uniquement les valeurs nécessaires au contrat et les normaliser dans
  les unités et types documentés.
- Limiter le travail effectué dans les callbacks d'export DCS. Éviter attente,
  boucle de retry, accès fichier par frame, calcul métier ou sérialisation
  lourde.
- Envoyer au mieux un datagramme compact par intervalle d'export configuré;
  ne pas laisser une erreur UDP bloquer le thread de simulation.
- En cas d'échec d'envoi, compter ou journaliser l'erreur de manière sobre et
  poursuivre à la prochaine occasion. Ne pas retarder la simulation pour
  garantir la livraison; UDP reste best-effort.
- Garder destination et fréquence configurables lorsque l'API DCS le permet;
  documenter les valeurs de déploiement au lieu de les présenter comme
  garanties universelles.
- Traiter `nil` ou une valeur non disponible comme inconnue (`null` ou champ
  omis selon le contrat), sans substituer un zéro qui paraîtrait mesuré.
- Isoler la collecte spécifique DCS et le transport dans l'adaptateur; aucune
  règle Bingo, enveloppe ou recommandation ne doit être implémentée dans
  `Export.lua`.
- Éviter toute donnée personnelle ou information de mission non nécessaire à
  l'aide à la décision.

Ces principes sont des exigences de conception à vérifier sur l'implémentation
réelle; ils ne constituent pas une preuve de non-blocage ou de compatibilité
avec toutes les versions de DCS.

## Capture JSONL pour le rejeu

Pour les essais hors simulateur, capturer chaque trame JSON envoyée sous forme
d'une ligne UTF-8 dans un fichier `.jsonl`, sans enveloppe additionnelle ni
messages de diagnostic mélangés au flux. Le rejeu utilise le même parseur que
le récepteur UDP :

```text
python -m app.cli replay --config config.json --input capture.jsonl
```

Les captures doivent couvrir des trames complètes, des champs optionnels
absents, des transitions de configuration, des valeurs inconnues et des
trames malformées. Une capture destinée aux tests doit être relisible et ne
pas contenir de données privées ou sensibles.

## Périmètre attendu pour valider la V1

La validation V1 doit être menée par étapes :

1. **Contrat** : vérifier indépendamment que les trames émises sont des objets
   JSON conformes à `schema_version: 1`, avec timestamp, types et unités
   attendus.
2. **Tests hors DCS** : utiliser les fixtures JSON/JSONL, le parseur,
   `DcsUdpReceiver` sur loopback, le runner, le moteur et l'Event Bus. Les tests
   couvrent les trames incomplètes/corrompues, la poursuite après erreur,
   l'ordre des recommandations et les trois scénarios E2E documentés.
3. **Essai d'intégration DCS** : après livraison d'un `Export.lua`, vérifier
   dans une mission de test que le flux UDP arrive au bon bind, que les
   timestamps et mesures évoluent correctement, que la perte/reprise du flux
   ne bloque pas la simulation, et que l'arrêt ferme proprement le récepteur.
4. **Rejeu** : conserver les captures d'essai autorisées en JSONL et rejouer
   les mêmes scénarios pour reproduire les résultats DSS sans relancer DCS.

Les tests présents couvrent les étapes hors DCS, dont l'UDP loopback et le
rejeu. Ils ne valident pas encore l'Export Lua, la compatibilité avec une
version du simulateur, la fréquence d'export réelle ni les performances en
mission. Toute mise en service nécessite ces validations séparées.
