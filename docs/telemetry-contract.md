# Contrat de télémétrie DCS JSON

L'adaptateur attend un objet JSON UTF-8 par datagramme UDP ou par ligne JSONL.
Le contrat `schema_version: 1` utilise des unités explicites et une date
ISO-8601. `timestamp` et `schema_version` sont obligatoires; les autres champs
sont optionnels. Un champ optionnel absent ou `null` devient une valeur
inconnue (`None`) dans le `FlightSnapshot`. Les mesures non finies sont aussi
normalisées en valeurs inconnues.

```json
{
  "schema_version": 1,
  "timestamp": "2026-12-09T11:00:00Z",
  "fuel_kg": 1800.0,
  "fuel_flow_kg_per_hour": 950.0,
  "indicated_airspeed_kmh": 540.0,
  "true_airspeed_kmh": 610.0,
  "mach": 0.82,
  "altitude_m": 8000.0,
  "vertical_speed_mps": -3.0,
  "g_load": 1.1,
  "angle_of_attack_deg": 4.0,
  "heading_deg": 270.0,
  "pitch_deg": -2.0,
  "roll_deg": 0.0,
  "gear_down": false,
  "airbrake_deployed": false,
  "flight_envelope": {
    "min_airspeed_kmh": 220.0,
    "max_airspeed_kmh": 900.0,
    "max_gear_airspeed_kmh": 500.0,
    "max_airbrake_airspeed_kmh": 600.0,
    "max_mach": 1.5,
    "min_altitude_m": 0.0,
    "max_altitude_m": 16000.0,
    "min_g": -3.0,
    "max_g": 8.0
  }
}
```

Les limites de l'enveloppe sont des valeurs fournies par l'émetteur; l'adaptateur
ne leur substitue aucune limite aéronautique. Les champs inconnus sont ignorés
pour permettre l'évolution du contrat. Une trame invalide est signalée par
`TelemetryFrameError`. Le récepteur UDP la journalise (ou appelle `on_error`)
et continue; le rejeu JSONL conserve les erreurs avec leur numéro de ligne et
continue à fournir les snapshots valides.

`DcsUdpReceiver` se lie par défaut à l'adresse choisie par l'appelant; pour un
Export Lua local, utiliser une adresse joignable (par exemple `127.0.0.1`) et
un port configuré identique à celui de l'émetteur. Le script de départ et ses
consignes d'installation sont décrits dans [dcs-export.md](./dcs-export.md).
Une capture hors ligne est relue via `replay_jsonl(path)`.
