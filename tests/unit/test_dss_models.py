from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta

import pytest

from dss.models import (
    Alert,
    FlightEnvelope,
    FlightSnapshot,
    Priority,
    Recommendation,
    Severity,
    estimate_fuel_flow_kg_per_hour,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_flight_snapshot_is_immutable() -> None:
    snapshot = FlightSnapshot(timestamp=NOW, fuel_kg=1200)

    with pytest.raises(FrozenInstanceError):
        snapshot.fuel_kg = 1000  # type: ignore[misc]


def test_missing_and_non_finite_measurements_are_normalized() -> None:
    snapshot = FlightSnapshot(
        timestamp=NOW,
        fuel_kg=float("nan"),
        indicated_airspeed_kmh=float("inf"),
        altitude_m=None,
    )

    assert snapshot.fuel_kg is None
    assert snapshot.indicated_airspeed_kmh is None
    assert snapshot.altitude_m is None


def test_flight_envelope_is_immutable_and_validates_bounds() -> None:
    envelope = FlightEnvelope(min_airspeed_kmh=200, max_airspeed_kmh=800)

    with pytest.raises(FrozenInstanceError):
        envelope.max_airspeed_kmh = 900  # type: ignore[misc]
    with pytest.raises(ValueError, match="airspeed"):
        FlightEnvelope(min_airspeed_kmh=800, max_airspeed_kmh=200)


def test_fuel_flow_is_unavailable_without_history_or_fuel_values() -> None:
    current = FlightSnapshot(timestamp=NOW, fuel_kg=1000)

    assert estimate_fuel_flow_kg_per_hour(None, current) is None
    assert (
        estimate_fuel_flow_kg_per_hour(
            FlightSnapshot(timestamp=NOW - timedelta(minutes=10)), current
        )
        is None
    )


def test_fuel_flow_is_estimated_only_for_valid_decreasing_fuel() -> None:
    previous = FlightSnapshot(timestamp=NOW, fuel_kg=1000)
    current = FlightSnapshot(
        timestamp=NOW + timedelta(minutes=10), fuel_kg=950
    )
    refueled = FlightSnapshot(
        timestamp=NOW + timedelta(minutes=10), fuel_kg=1050
    )
    same_time = FlightSnapshot(timestamp=NOW, fuel_kg=950)

    assert estimate_fuel_flow_kg_per_hour(previous, current) == pytest.approx(300)
    assert estimate_fuel_flow_kg_per_hour(previous, refueled) is None
    assert estimate_fuel_flow_kg_per_hour(previous, same_time) is None


def test_recommendations_have_orderable_priority_and_alert_severity() -> None:
    critical = Recommendation("FUEL", "Return to base", Priority.CRITICAL)
    routine = Recommendation("TRIM", "Trim aircraft", Priority.LOW)
    alert = Alert("OVERSPEED", "Reduce speed", Priority.HIGH, severity=Severity.WARNING)

    assert sorted((routine, critical), key=lambda item: item.priority) == [
        critical,
        routine,
    ]
    assert alert.severity is Severity.WARNING
    with pytest.raises(FrozenInstanceError):
        alert.severity = Severity.CRITICAL  # type: ignore[misc]


def test_recommendations_reject_empty_content() -> None:
    with pytest.raises(ValueError, match="code"):
        Recommendation(" ", "message")
    with pytest.raises(ValueError, match="message"):
        Recommendation("CODE", " ")
