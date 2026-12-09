from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from dss.models import (
    FlightEnvelope,
    FlightSnapshot,
    Priority,
    Recommendation,
)
from dss.rules import BingoRule, ConfigEnvelopeRule, RuleEngine

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def snapshot(**values: object) -> FlightSnapshot:
    return FlightSnapshot(timestamp=NOW, **values)


def test_bingo_threshold_includes_the_exact_threshold() -> None:
    rule = BingoRule(bingo_fuel_kg=1000)
    exact_threshold = snapshot(fuel_kg=1000)

    first_evaluation = rule.evaluate(exact_threshold, ())
    assert first_evaluation == rule.evaluate(exact_threshold, ())
    assert [item.code for item in first_evaluation] == ["BINGO_FUEL"]
    assert rule.evaluate(snapshot(fuel_kg=1000.1), ()) == ()


def test_return_fuel_margin_triggers_at_zero_margin() -> None:
    rule = BingoRule(bingo_fuel_kg=1000, return_fuel_required_kg=850)

    alerts = rule.evaluate(snapshot(fuel_kg=850), ())

    assert [item.code for item in alerts] == ["RETURN_FUEL_MARGIN", "BINGO_FUEL"]
    assert alerts[0].priority is Priority.CRITICAL
    assert "0.0 kg margin" in alerts[0].message


def test_fuel_flow_uses_reported_value_or_prior_snapshot() -> None:
    rule = BingoRule(max_fuel_flow_kg_per_hour=100, bingo_fuel_kg=0)
    previous = FlightSnapshot(timestamp=NOW, fuel_kg=1200)
    at_limit = FlightSnapshot(
        timestamp=NOW + timedelta(hours=1), fuel_kg=1100
    )
    above_limit = FlightSnapshot(
        timestamp=NOW + timedelta(hours=1),
        fuel_kg=1099,
        fuel_flow_kg_per_hour=101,
    )
    first_frame = FlightSnapshot(timestamp=NOW, fuel_kg=1200)

    assert rule.evaluate(at_limit, (previous,)) == ()
    assert rule.evaluate(first_frame, ()) == ()
    assert [item.code for item in rule.evaluate(above_limit, (previous,))] == [
        "HIGH_FUEL_FLOW"
    ]


def test_sudden_fuel_drop_triggers_only_above_configured_limit() -> None:
    rule = BingoRule(bingo_fuel_kg=0, sudden_fuel_drop_kg=100)
    previous = FlightSnapshot(timestamp=NOW, fuel_kg=1000)
    exact_drop = FlightSnapshot(
        timestamp=NOW + timedelta(minutes=1), fuel_kg=900
    )
    large_drop = FlightSnapshot(
        timestamp=NOW + timedelta(minutes=1), fuel_kg=899
    )

    assert rule.evaluate(exact_drop, (previous,)) == ()
    assert [item.code for item in rule.evaluate(large_drop, (previous,))] == [
        "SUDDEN_FUEL_DROP"
    ]
    assert rule.evaluate(large_drop, ()) == ()


def test_bingo_rule_skips_unknown_fuel_and_accepts_explicit_flow() -> None:
    rule = BingoRule(
        bingo_fuel_kg=1000,
        max_fuel_flow_kg_per_hour=100,
    )

    assert rule.evaluate(snapshot(fuel_kg=None), ()) == ()
    assert [
        item.code
        for item in rule.evaluate(
            snapshot(fuel_kg=None, fuel_flow_kg_per_hour=101), ()
        )
    ] == ["HIGH_FUEL_FLOW"]


def test_bingo_rule_rejects_inconsistent_thresholds() -> None:
    with pytest.raises(ValueError, match="at least"):
        BingoRule(bingo_fuel_kg=800, return_fuel_required_kg=900)


def test_configuration_speed_limits_trigger_only_when_exceeded() -> None:
    rule = ConfigEnvelopeRule()
    limits = FlightEnvelope(
        max_airspeed_kmh=900,
        max_gear_airspeed_kmh=500,
        max_airbrake_airspeed_kmh=600,
    )

    at_gear_limit = snapshot(
        indicated_airspeed_kmh=500, gear_down=True, flight_envelope=limits
    )
    over_gear_limit = snapshot(
        indicated_airspeed_kmh=501, gear_down=True, flight_envelope=limits
    )
    at_airbrake_limit = snapshot(
        indicated_airspeed_kmh=600,
        airbrake_deployed=True,
        flight_envelope=limits,
    )
    over_airbrake_limit = snapshot(
        indicated_airspeed_kmh=601,
        airbrake_deployed=True,
        flight_envelope=limits,
    )

    assert rule.evaluate(at_gear_limit, ()) == ()
    assert [item.code for item in rule.evaluate(over_gear_limit, ())] == [
        "GEAR_OVERSPEED"
    ]
    assert rule.evaluate(at_airbrake_limit, ()) == ()
    assert [item.code for item in rule.evaluate(over_airbrake_limit, ())] == [
        "AIRBRAKE_OVERSPEED"
    ]


def test_general_envelope_checks_mach_altitude_and_airspeed() -> None:
    rule = ConfigEnvelopeRule()
    limits = FlightEnvelope(
        min_airspeed_kmh=250,
        max_airspeed_kmh=800,
        max_mach=1.5,
        min_altitude_m=1000,
        max_altitude_m=15000,
    )

    alerts = rule.evaluate(
        snapshot(
            indicated_airspeed_kmh=801,
            mach=1.6,
            altitude_m=15001,
            flight_envelope=limits,
        ),
        (),
    )

    assert [item.code for item in alerts] == [
        "ENVELOPE_AIRSPEED_HIGH",
        "ENVELOPE_MACH_HIGH",
        "ENVELOPE_ALTITUDE_HIGH",
    ]
    assert all(item.rationale for item in alerts)


def test_unknown_configuration_or_measurements_do_not_create_alerts() -> None:
    rule = ConfigEnvelopeRule()

    assert rule.evaluate(snapshot(indicated_airspeed_kmh=900), ()) == ()
    assert rule.evaluate(
        snapshot(
            indicated_airspeed_kmh=None,
            gear_down=True,
            flight_envelope=FlightEnvelope(max_gear_airspeed_kmh=500),
        ),
        (),
    ) == ()


class StaticRule:
    def __init__(self, recommendations: tuple[Recommendation, ...]) -> None:
        self.recommendations = recommendations
        self.received_history: tuple[FlightSnapshot, ...] = ()

    def evaluate(
        self, snapshot: FlightSnapshot, history: Sequence[FlightSnapshot]
    ) -> tuple[Recommendation, ...]:
        self.received_history = tuple(history)
        return self.recommendations


def test_rule_engine_bounds_history_sorts_and_caps_recommendations() -> None:
    emitted = (
        Recommendation("LOW", "Low", Priority.LOW),
        Recommendation("CRITICAL", "Critical", Priority.CRITICAL),
        Recommendation("HIGH", "High", Priority.HIGH),
    )
    rule = StaticRule(emitted)
    engine = RuleEngine((rule,), history_limit=2, max_recommendations=2)
    history = tuple(
        FlightSnapshot(timestamp=NOW + timedelta(seconds=index))
        for index in range(4)
    )

    result = engine.evaluate(snapshot(), history)

    assert [item.code for item in result] == ["CRITICAL", "HIGH"]
    assert rule.received_history == history[-2:]


def test_rule_engine_propagates_invalid_rule_output() -> None:
    class InvalidRule:
        def evaluate(
            self, snapshot: FlightSnapshot, history: Sequence[FlightSnapshot]
        ) -> tuple[object, ...]:
            return (object(),)

    engine = RuleEngine((InvalidRule(),))  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="non-Recommendation"):
        engine.evaluate(snapshot())
