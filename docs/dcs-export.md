# Connexion DCS World — principes et validation V1

## Périmètre actuel

Le dépôt contient le récepteur UDP (`DcsUdpReceiver`), le parseur du contrat
JSON, le rejeu hors ligne (`replay_jsonl`) et un script de départ dans
[`scripts/dcs/Export.lua`](../scripts/dcs/Export.lua). **Ce script n'a pas été
exécuté ni validé dans DCS World**; il sert de base à vérifier sur la version
du simulateur et l'appareil ciblés.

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

## Principes et limites du script de départ

Le script livré applique une partie de ces principes, mais ne les garantit pas
encore dans DCS. Il doit être vérifié sur l'installation et l'appareil ciblés
avant tout usage; voir les champs et hypothèses détaillés ci-dessous.

L'adaptateur doit rester un pont de télémétrie léger :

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

## Installation et usage

1. Sauvegarder tout `Export.lua` déjà présent. Le script appelle les callbacks
   existants s'ils sont définis avant son chargement, mais une installation
   DCS ou un autre mod peut avoir ses propres mécanismes d'export; fusionner
   les callbacks au lieu d'écraser une configuration existante.
2. Copier ou fusionner [`scripts/dcs/Export.lua`](../scripts/dcs/Export.lua)
   dans le répertoire `Scripts` du profil DCS World utilisé (généralement
   `Saved Games\\DCS\\Scripts\\Export.lua`; le nom du profil peut différer).
3. En tête du fichier, régler `DSS_CONFIG.host`, `DSS_CONFIG.port` et
   `DSS_CONFIG.interval_seconds`. Les valeurs fournies (`127.0.0.1`,
   `7778`, `0.2` s) sont des valeurs d'exemple, pas des exigences DCS. Le port
   doit correspondre au `network.port` du CLI et l'adresse doit être
   joignable depuis l'environnement DCS.
4. Optionnellement régler `DSS_CONFIG.jsonl_path` à un chemin absolu où DCS a
   le droit d'écrire. La capture est désactivée par défaut. Les écritures sont
   bufferisées; elles ne sont vidées qu'à l'arrêt normal de l'export.
5. Installer le projet côté Python (`python -m pip install -e .`) puis lancer
   le récepteur, par exemple :

   ```text
   python -m app.cli live --config config.json
   ```

Le script tente de charger LuaSocket au démarrage. Si la bibliothèque ou le
socket UDP n'est pas disponible, il écrit un diagnostic DCS et n'interrompt
pas la mission. Les getters DCS sont appelés individuellement sous protection;
un getter absent, en erreur ou non fini est omis du JSON.

## Champs émis par le script de départ

Les appels actuellement utilisés sont `LoGetFuelWeight`,
`LoGetIndicatedAirSpeed`, `LoGetTrueAirSpeed`, `LoGetMachNumber`,
`LoGetAltitude`, `LoGetVerticalVelocity`, `LoGetAngleOfAttack`,
`LoGetHeading`, `LoGetPitch` et `LoGetRoll`. Les vitesses sont converties de
m/s en km/h; les angles sont convertis de radians en degrés; les unités des
autres valeurs sont celles indiquées par le contrat. **Confirmer la
disponibilité, le type, l'unité, le signe et la plage de chaque valeur dans
une mission de test et selon la version DCS ciblée.** Des valeurs erronées
mais finies ne peuvent pas être détectées par le filtre de non-fini.

Le script n'émet volontairement pas `fuel_flow_kg_per_hour`, `g_load`,
`gear_down`, `airbrake_deployed` ni `flight_envelope`: les champs fuel-flow et
g ne sont pas déduits d'une API vérifiée ici, et les draw arguments de train /
aérofreins sont spécifiques à l'appareil. Ils restent absents jusqu'à
vérification de leur source, unité et sémantique Mirage 2000C. Aucune valeur
de `FlightEnvelope` ni aucun seuil aéronautique n'est codé dans l'exporteur.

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
3. **Essai d'intégration DCS** : vérifier le script de départ dans une mission
   de test que le flux UDP arrive au bon bind, que les timestamps et mesures
   évoluent correctement, que la perte/reprise du flux ne bloque pas la
   simulation, et que l'arrêt ferme proprement le récepteur.
4. **Rejeu** : conserver les captures d'essai autorisées en JSONL et rejouer
   les mêmes scénarios pour reproduire les résultats DSS sans relancer DCS.

Les tests présents couvrent les étapes hors DCS, dont l'UDP loopback, le rejeu
et une fixture simulant la forme de trame de cet exporteur. Ils ne lancent pas
Lua et ne valident pas le script, l'Export Lua réel, la compatibilité avec une
version du simulateur, la disponibilité/unités réelles des getters, la
fréquence d'export ni les performances en mission. Toute mise en service
nécessite ces validations séparées.
