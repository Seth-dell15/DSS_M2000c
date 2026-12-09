"""Immutable domain models for Mirage 2000C decision support."""

import math
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, IntEnum


def _finite_or_none(value: float | None, field_name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field_name} must be a number or None")
    normalized = float(value)
    return normalized if math.isfinite(normalized) else None


def _validate_bounds(
    lower: float | None, upper: float | None, field_name: str
) -> None:
    if lower is not None and upper is not None and lower > upper:
        raise ValueError(f"{field_name} lower bound must not exceed upper bound")


@dataclass(frozen=True, slots=True)
class FlightEnvelope:
    """Optional aircraft flight-envelope limits, in explicitly named units."""

    min_airspeed_kmh: float | None = None
    max_airspeed_kmh: float | None = None
    max_gear_airspeed_kmh: float | None = None
    max_airbrake_airspeed_kmh: float | None = None
    max_mach: float | None = None
    min_altitude_m: float | None = None
    max_altitude_m: float | None = None
    min_g: float | None = None
    max_g: float | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "min_airspeed_kmh",
            "max_airspeed_kmh",
            "max_gear_airspeed_kmh",
            "max_airbrake_airspeed_kmh",
            "max_mach",
            "min_altitude_m",
            "max_altitude_m",
            "min_g",
            "max_g",
        ):
            value = _finite_or_none(getattr(self, field_name), field_name)
            object.__setattr__(self, field_name, value)

        _validate_bounds(
            self.min_airspeed_kmh, self.max_airspeed_kmh, "airspeed"
        )
        for field_name in (
            "min_airspeed_kmh",
            "max_airspeed_kmh",
            "max_gear_airspeed_kmh",
            "max_airbrake_airspeed_kmh",
            "max_mach",
        ):
            value = getattr(self, field_name)
            if value is not None and value < 0:
                raise ValueError(f"{field_name} must not be negative")
        _validate_bounds(self.min_altitude_m, self.max_altitude_m, "altitude")
        _validate_bounds(self.min_g, self.max_g, "g-load")


@dataclass(frozen=True, slots=True)
class FlightSnapshot:
    """A normalized, immutable observation of aircraft state at one instant."""

    timestamp: datetime
    fuel_kg: float | None = None
    fuel_flow_kg_per_hour: float | None = None
    indicated_airspeed_kmh: float | None = None
    true_airspeed_kmh: float | None = None
    mach: float | None = None
    altitude_m: float | None = None
    vertical_speed_mps: float | None = None
    g_load: float | None = None
    angle_of_attack_deg: float | None = None
    heading_deg: float | None = None
    pitch_deg: float | None = None
    roll_deg: float | None = None
    gear_down: bool | None = None
    airbrake_deployed: bool | None = None
    flight_envelope: FlightEnvelope | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime")
        for field_name in (
            "fuel_kg",
            "fuel_flow_kg_per_hour",
            "indicated_airspeed_kmh",
            "true_airspeed_kmh",
            "mach",
            "altitude_m",
            "vertical_speed_mps",
            "g_load",
            "angle_of_attack_deg",
            "heading_deg",
            "pitch_deg",
            "roll_deg",
        ):
            value = _finite_or_none(getattr(self, field_name), field_name)
            object.__setattr__(self, field_name, value)

        for field_name in ("fuel_kg", "fuel_flow_kg_per_hour", "mach"):
            value = getattr(self, field_name)
            if value is not None and value < 0:
                raise ValueError(f"{field_name} must not be negative")

        for field_name in ("gear_down", "airbrake_deployed"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, bool):
                raise TypeError(f"{field_name} must be a bool or None")
        if self.flight_envelope is not None and not isinstance(
            self.flight_envelope, FlightEnvelope
        ):
            raise TypeError("flight_envelope must be a FlightEnvelope or None")


def estimate_fuel_flow_kg_per_hour(
    previous: FlightSnapshot | None, current: FlightSnapshot
) -> float | None:
    """Estimate fuel use from two snapshots; return None when it is unknowable."""
    if previous is None or previous.fuel_kg is None or current.fuel_kg is None:
        return None

    try:
        elapsed_seconds = (current.timestamp - previous.timestamp).total_seconds()
    except TypeError:
        return None
    if elapsed_seconds <= 0 or current.fuel_kg > previous.fuel_kg:
        return None

    return (previous.fuel_kg - current.fuel_kg) * 3600 / elapsed_seconds


class Priority(IntEnum):
    """Recommendation priority; smaller values are more urgent."""

    CRITICAL = 1
    HIGH = 2
    NORMAL = 3
    LOW = 4


class Severity(Enum):
    INFO = "info"
    ADVISORY = "advisory"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class Recommendation:
    code: str
    message: str
    priority: Priority = Priority.NORMAL
    created_at: datetime | None = None
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValueError("code must not be empty")
        if not self.message.strip():
            raise ValueError("message must not be empty")
        if not isinstance(self.rationale, str):
            raise TypeError("rationale must be a string")
        if not isinstance(self.priority, Priority):
            raise TypeError("priority must be a Priority")
        if self.created_at is not None and not isinstance(self.created_at, datetime):
            raise TypeError("created_at must be a datetime or None")


@dataclass(frozen=True, slots=True)
class Alert(Recommendation):
    severity: Severity = Severity.WARNING

    def __post_init__(self) -> None:
        super(Alert, self).__post_init__()
        if not isinstance(self.severity, Severity):
            raise TypeError("severity must be a Severity")
