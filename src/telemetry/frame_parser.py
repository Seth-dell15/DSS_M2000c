"""Decode the versioned DCS JSON contract into DSS flight snapshots."""

import json
from collections.abc import Mapping
from datetime import datetime
from typing import TypeAlias

from dss.models import FlightEnvelope, FlightSnapshot

FrameData: TypeAlias = Mapping[str, object]


class TelemetryFrameError(ValueError):
    """Raised when a telemetry frame cannot be normalized."""


def parse_dcs_frame(payload: str | bytes | FrameData) -> FlightSnapshot:
    """Parse one JSON frame or decoded object into a normalized snapshot."""
    if isinstance(payload, (str, bytes)):
        try:
            frame = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
            raise TelemetryFrameError("invalid JSON payload") from error
    elif isinstance(payload, Mapping):
        frame = payload
    else:
        raise TelemetryFrameError("frame must be JSON text or a mapping")

    if not isinstance(frame, Mapping):
        raise TelemetryFrameError("JSON frame must be an object")

    schema_version = frame.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version != 1
    ):
        raise TelemetryFrameError("schema_version must be 1")
    timestamp = _parse_timestamp(frame.get("timestamp"))
    envelope = _parse_envelope(frame.get("flight_envelope"))

    try:
        return FlightSnapshot(
            timestamp=timestamp,
            fuel_kg=_number(frame, "fuel_kg"),
            fuel_flow_kg_per_hour=_number(frame, "fuel_flow_kg_per_hour"),
            indicated_airspeed_kmh=_number(frame, "indicated_airspeed_kmh"),
            true_airspeed_kmh=_number(frame, "true_airspeed_kmh"),
            mach=_number(frame, "mach"),
            altitude_m=_number(frame, "altitude_m"),
            vertical_speed_mps=_number(frame, "vertical_speed_mps"),
            g_load=_number(frame, "g_load"),
            angle_of_attack_deg=_number(frame, "angle_of_attack_deg"),
            heading_deg=_number(frame, "heading_deg"),
            pitch_deg=_number(frame, "pitch_deg"),
            roll_deg=_number(frame, "roll_deg"),
            gear_down=_boolean(frame, "gear_down"),
            airbrake_deployed=_boolean(frame, "airbrake_deployed"),
            flight_envelope=envelope,
        )
    except (TypeError, ValueError) as error:
        raise TelemetryFrameError(f"invalid flight state: {error}") from error


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise TelemetryFrameError("timestamp must be a non-empty ISO-8601 string")
    normalized = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    try:
        return datetime.fromisoformat(normalized)
    except ValueError as error:
        raise TelemetryFrameError("timestamp is not valid ISO-8601") from error


def _number(frame: FrameData, name: str) -> float | None:
    value = frame.get(name)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TelemetryFrameError(f"{name} must be a number or null")
    try:
        return float(value)
    except OverflowError as error:
        raise TelemetryFrameError(f"{name} is outside the supported numeric range") from error


def _boolean(frame: FrameData, name: str) -> bool | None:
    value = frame.get(name)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise TelemetryFrameError(f"{name} must be a boolean or null")
    return value


def _parse_envelope(value: object) -> FlightEnvelope | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise TelemetryFrameError("flight_envelope must be an object or null")

    fields = (
        "min_airspeed_kmh",
        "max_airspeed_kmh",
        "max_gear_airspeed_kmh",
        "max_airbrake_airspeed_kmh",
        "max_mach",
        "min_altitude_m",
        "max_altitude_m",
        "min_g",
        "max_g",
    )
    parsed = {name: _number(value, name) for name in fields}
    try:
        return FlightEnvelope(**parsed)
    except (TypeError, ValueError) as error:
        raise TelemetryFrameError(f"invalid flight envelope: {error}") from error
