"""Deterministic DSS rules and bounded rule evaluation."""

from collections.abc import Iterable, Sequence
from math import isfinite
from typing import Protocol

from .models import (
    Alert,
    FlightSnapshot,
    Priority,
    Recommendation,
    Severity,
    estimate_fuel_flow_kg_per_hour,
)


class Rule(Protocol):
    """A stateless evaluator receiving a snapshot and prior snapshots."""

    def evaluate(
        self, snapshot: FlightSnapshot, history: Sequence[FlightSnapshot]
    ) -> Iterable[Recommendation]: ...


class RuleEngine:
    """Evaluate rules and return the most urgent recommendations first."""

    def __init__(
        self,
        rules: Sequence[Rule],
        *,
        history_limit: int = 8,
        max_recommendations: int = 5,
    ) -> None:
        if (
            isinstance(history_limit, bool)
            or not isinstance(history_limit, int)
            or history_limit < 1
        ):
            raise ValueError("history_limit must be at least 1")
        if (
            isinstance(max_recommendations, bool)
            or not isinstance(max_recommendations, int)
            or max_recommendations < 1
        ):
            raise ValueError("max_recommendations must be at least 1")
        self._rules = tuple(rules)
        self._history_limit = history_limit
        self._max_recommendations = max_recommendations

    def evaluate(
        self,
        snapshot: FlightSnapshot,
        history: Sequence[FlightSnapshot] = (),
    ) -> tuple[Recommendation, ...]:
        """Evaluate using prior snapshots ordered oldest to newest."""
        if not isinstance(snapshot, FlightSnapshot):
            raise TypeError("snapshot must be a FlightSnapshot")
        if any(not isinstance(item, FlightSnapshot) for item in history):
            raise TypeError("history must contain only FlightSnapshot instances")
        recent_history = tuple(history[-self._history_limit :])

        recommendations: list[Recommendation] = []
        for rule in self._rules:
            for recommendation in rule.evaluate(snapshot, recent_history):
                if not isinstance(recommendation, Recommendation):
                    raise TypeError(
                        f"{type(rule).__name__} returned a non-Recommendation value"
                    )
                recommendations.append(recommendation)

        recommendations.sort(key=lambda recommendation: recommendation.priority)
        return tuple(recommendations[: self._max_recommendations])


def _validate_threshold(name: str, value: float | None) -> None:
    if value is None:
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{name} must be a finite non-negative number")


class BingoRule:
    """Fuel warnings with explicit Bingo, reserve, and consumption thresholds."""

    def __init__(
        self,
        bingo_fuel_kg: float,
        *,
        return_fuel_required_kg: float | None = None,
        max_fuel_flow_kg_per_hour: float | None = None,
        sudden_fuel_drop_kg: float | None = None,
    ) -> None:
        if bingo_fuel_kg is None:
            raise ValueError("bingo_fuel_kg is required")
        _validate_threshold("bingo_fuel_kg", bingo_fuel_kg)
        _validate_threshold("return_fuel_required_kg", return_fuel_required_kg)
        _validate_threshold("max_fuel_flow_kg_per_hour", max_fuel_flow_kg_per_hour)
        _validate_threshold("sudden_fuel_drop_kg", sudden_fuel_drop_kg)
        if (
            return_fuel_required_kg is not None
            and bingo_fuel_kg < return_fuel_required_kg
        ):
            raise ValueError("Bingo fuel must be at least the return fuel required")

        self._bingo_fuel_kg = float(bingo_fuel_kg)
        self._return_fuel_required_kg = (
            float(return_fuel_required_kg)
            if return_fuel_required_kg is not None
            else None
        )
        self._max_fuel_flow_kg_per_hour = (
            float(max_fuel_flow_kg_per_hour)
            if max_fuel_flow_kg_per_hour is not None
            else None
        )
        self._sudden_fuel_drop_kg = (
            float(sudden_fuel_drop_kg)
            if sudden_fuel_drop_kg is not None
            else None
        )

    def evaluate(
        self, snapshot: FlightSnapshot, history: Sequence[FlightSnapshot]
    ) -> tuple[Recommendation, ...]:
        alerts: list[Recommendation] = []
        fuel = snapshot.fuel_kg

        if fuel is not None:
            if (
                self._return_fuel_required_kg is not None
                and fuel <= self._return_fuel_required_kg
            ):
                margin = fuel - self._return_fuel_required_kg
                alerts.append(
                    Alert(
                        code="RETURN_FUEL_MARGIN",
                        message=f"Return-fuel reserve reached ({margin:.1f} kg margin).",
                        rationale=(
                            f"Fuel is {fuel:.1f} kg; the configured minimum for return "
                            f"is {self._return_fuel_required_kg:.1f} kg."
                        ),
                        priority=Priority.CRITICAL,
                        severity=Severity.CRITICAL,
                        created_at=snapshot.timestamp,
                    )
                )
            if fuel <= self._bingo_fuel_kg:
                alerts.append(
                    Alert(
                        code="BINGO_FUEL",
                        message=f"Bingo fuel reached ({fuel:.1f} kg).",
                        rationale=(
                            f"Fuel {fuel:.1f} kg is at or below the configured Bingo "
                            f"threshold {self._bingo_fuel_kg:.1f} kg."
                        ),
                        priority=Priority.HIGH,
                        severity=Severity.WARNING,
                        created_at=snapshot.timestamp,
                    )
                )

        previous = history[-1] if history else None
        flow = snapshot.fuel_flow_kg_per_hour
        if flow is None:
            flow = estimate_fuel_flow_kg_per_hour(previous, snapshot)
        if (
            flow is not None
            and self._max_fuel_flow_kg_per_hour is not None
            and flow > self._max_fuel_flow_kg_per_hour
        ):
            alerts.append(
                Alert(
                    code="HIGH_FUEL_FLOW",
                    message=f"Fuel consumption is high ({flow:.1f} kg/h).",
                    rationale=(
                        f"Observed consumption {flow:.1f} kg/h exceeds the configured "
                        f"limit {self._max_fuel_flow_kg_per_hour:.1f} kg/h."
                    ),
                    priority=Priority.HIGH,
                    severity=Severity.WARNING,
                    created_at=snapshot.timestamp,
                )
            )

        if self._sudden_fuel_drop_kg is not None and previous is not None:
            drop = None
            if previous.fuel_kg is not None and fuel is not None:
                try:
                    elapsed = (
                        snapshot.timestamp - previous.timestamp
                    ).total_seconds()
                except TypeError:
                    elapsed = 0
                if elapsed > 0:
                    drop = previous.fuel_kg - fuel
            if drop is not None and drop > self._sudden_fuel_drop_kg:
                alerts.append(
                    Alert(
                        code="SUDDEN_FUEL_DROP",
                        message=f"Sudden fuel drop detected ({drop:.1f} kg).",
                        rationale=(
                            f"Fuel decreased by {drop:.1f} kg since the previous "
                            f"snapshot, exceeding the configured "
                            f"{self._sudden_fuel_drop_kg:.1f} kg limit."
                        ),
                        priority=Priority.CRITICAL,
                        severity=Severity.CRITICAL,
                        created_at=snapshot.timestamp,
                    )
                )

        return tuple(alerts)


class ConfigEnvelopeRule:
    """Check measured flight state against supplied envelope/configuration limits."""

    def evaluate(
        self, snapshot: FlightSnapshot, history: Sequence[FlightSnapshot]
    ) -> tuple[Recommendation, ...]:
        del history
        envelope = snapshot.flight_envelope
        if envelope is None:
            return ()

        alerts: list[Recommendation] = []
        speed = snapshot.indicated_airspeed_kmh
        if speed is not None:
            if envelope.max_airspeed_kmh is not None and speed > envelope.max_airspeed_kmh:
                alerts.append(
                    self._alert(
                        snapshot,
                        "ENVELOPE_AIRSPEED_HIGH",
                        f"Airspeed exceeds the envelope ({speed:.1f} km/h).",
                        f"Indicated airspeed {speed:.1f} km/h exceeds the "
                        f"{envelope.max_airspeed_kmh:.1f} km/h limit.",
                    )
                )
            if envelope.min_airspeed_kmh is not None and speed < envelope.min_airspeed_kmh:
                alerts.append(
                    self._alert(
                        snapshot,
                        "ENVELOPE_AIRSPEED_LOW",
                        f"Airspeed is below the envelope ({speed:.1f} km/h).",
                        f"Indicated airspeed {speed:.1f} km/h is below the "
                        f"{envelope.min_airspeed_kmh:.1f} km/h minimum.",
                    )
                )
            if (
                snapshot.gear_down is True
                and envelope.max_gear_airspeed_kmh is not None
                and speed > envelope.max_gear_airspeed_kmh
            ):
                alerts.append(
                    self._alert(
                        snapshot,
                        "GEAR_OVERSPEED",
                        f"Landing gear speed limit exceeded ({speed:.1f} km/h).",
                        f"Gear is down at {speed:.1f} km/h, above the configured "
                        f"{envelope.max_gear_airspeed_kmh:.1f} km/h limit.",
                        severity=Severity.CRITICAL,
                        priority=Priority.CRITICAL,
                    )
                )
            if (
                snapshot.airbrake_deployed is True
                and envelope.max_airbrake_airspeed_kmh is not None
                and speed > envelope.max_airbrake_airspeed_kmh
            ):
                alerts.append(
                    self._alert(
                        snapshot,
                        "AIRBRAKE_OVERSPEED",
                        f"Airbrake speed limit exceeded ({speed:.1f} km/h).",
                        f"Airbrakes are deployed at {speed:.1f} km/h, above the "
                        f"configured {envelope.max_airbrake_airspeed_kmh:.1f} km/h limit.",
                        severity=Severity.CRITICAL,
                        priority=Priority.CRITICAL,
                    )
                )

        if (
            snapshot.mach is not None
            and envelope.max_mach is not None
            and snapshot.mach > envelope.max_mach
        ):
            alerts.append(
                self._alert(
                    snapshot,
                    "ENVELOPE_MACH_HIGH",
                    f"Mach limit exceeded ({snapshot.mach:.2f}).",
                    f"Mach {snapshot.mach:.2f} exceeds the configured "
                    f"{envelope.max_mach:.2f} limit.",
                )
            )
        if (
            snapshot.altitude_m is not None
            and envelope.max_altitude_m is not None
            and snapshot.altitude_m > envelope.max_altitude_m
        ):
            alerts.append(
                self._alert(
                    snapshot,
                    "ENVELOPE_ALTITUDE_HIGH",
                    f"Altitude exceeds the envelope ({snapshot.altitude_m:.0f} m).",
                    f"Altitude {snapshot.altitude_m:.0f} m exceeds the configured "
                    f"{envelope.max_altitude_m:.0f} m limit.",
                )
            )
        if (
            snapshot.altitude_m is not None
            and envelope.min_altitude_m is not None
            and snapshot.altitude_m < envelope.min_altitude_m
        ):
            alerts.append(
                self._alert(
                    snapshot,
                    "ENVELOPE_ALTITUDE_LOW",
                    f"Altitude is below the envelope ({snapshot.altitude_m:.0f} m).",
                    f"Altitude {snapshot.altitude_m:.0f} m is below the configured "
                    f"{envelope.min_altitude_m:.0f} m minimum.",
                )
            )
        if (
            snapshot.g_load is not None
            and envelope.max_g is not None
            and snapshot.g_load > envelope.max_g
        ):
            alerts.append(
                self._alert(
                    snapshot,
                    "ENVELOPE_G_HIGH",
                    f"G-load exceeds the envelope ({snapshot.g_load:.1f} g).",
                    f"G-load {snapshot.g_load:.1f} exceeds the configured "
                    f"{envelope.max_g:.1f} g maximum.",
                )
            )
        if (
            snapshot.g_load is not None
            and envelope.min_g is not None
            and snapshot.g_load < envelope.min_g
        ):
            alerts.append(
                self._alert(
                    snapshot,
                    "ENVELOPE_G_LOW",
                    f"G-load is below the envelope ({snapshot.g_load:.1f} g).",
                    f"G-load {snapshot.g_load:.1f} is below the configured "
                    f"{envelope.min_g:.1f} g minimum.",
                )
            )
        return tuple(alerts)

    @staticmethod
    def _alert(
        snapshot: FlightSnapshot,
        code: str,
        message: str,
        rationale: str,
        *,
        severity: Severity = Severity.WARNING,
        priority: Priority = Priority.HIGH,
    ) -> Alert:
        return Alert(
            code=code,
            message=message,
            rationale=rationale,
            priority=priority,
            severity=severity,
            created_at=snapshot.timestamp,
        )
