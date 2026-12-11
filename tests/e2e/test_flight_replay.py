import json
from io import StringIO
from itertools import count
from pathlib import Path

from dss.event_bus import EventBus
from dss.models import FlightSnapshot, Priority, Recommendation
from dss.rules import BingoRule, ConfigEnvelopeRule, RuleEngine
from telemetry import ReplayResult, replay_jsonl
from ui import ConsoleRecommendationPresenter

FIXTURES = Path(__file__).parent / "fixtures"
BINGO_FUEL_KG = 1200


def run_replay(path: Path) -> tuple[ReplayResult, list[dict[str, object]]]:
    result = replay_jsonl(path)
    bus = EventBus()
    stream = StringIO()
    ticks = count()
    presenter = ConsoleRecommendationPresenter(
        bus,
        stream=stream,
        repeat_interval_seconds=30,
        clock=lambda: next(ticks) / 10,
    )
    engine = RuleEngine((BingoRule(BINGO_FUEL_KG), ConfigEnvelopeRule()))
    history: list[FlightSnapshot] = []
    published_snapshots: list[FlightSnapshot] = []
    bus.subscribe(FlightSnapshot, published_snapshots.append)

    with presenter:
        for snapshot in result.snapshots:
            bus.publish(snapshot)
            recommendations = engine.evaluate(snapshot, tuple(history))
            for recommendation in recommendations:
                bus.publish(recommendation)
            history.append(snapshot)
    assert tuple(published_snapshots) == result.snapshots
    rendered = [json.loads(line) for line in stream.getvalue().splitlines()]
    return result, rendered


def test_normal_fuel_descent_presents_bingo_once_in_priority_order() -> None:
    result, output = run_replay(FIXTURES / "normal_fuel_descent.jsonl")

    assert result.issues == ()
    assert len(result.snapshots) == 4
    assert [item["code"] for item in output] == ["BINGO_FUEL"]
    assert output[0]["priority"] == "high"
    assert "1200.0 kg" in str(output[0]["rationale"])


def test_takeoff_warns_when_gear_remains_down_but_not_after_retraction() -> None:
    forgotten, warning_output = run_replay(
        FIXTURES / "takeoff_gear_forgotten.jsonl"
    )
    retracted, safe_output = run_replay(
        FIXTURES / "takeoff_gear_retracted.jsonl"
    )

    assert forgotten.issues == ()
    assert retracted.issues == ()
    assert [item["code"] for item in warning_output] == ["GEAR_OVERSPEED"]
    assert warning_output[0]["priority"] == "critical"
    assert safe_output == []


def test_telemetry_loss_is_reported_and_replay_recovers_to_bingo_alert() -> None:
    result, output = run_replay(FIXTURES / "telemetry_loss_recovery.jsonl")

    assert len(result.snapshots) == 5
    assert [issue.line_number for issue in result.issues] == [4]
    assert [item["code"] for item in output] == ["BINGO_FUEL"]
    assert output[0]["event"] == "recommendation"


def test_presenter_deduplicates_repeats_and_allows_priority_escalation() -> None:
    bus = EventBus()
    stream = StringIO()
    ticks = [1.0]
    presenter = ConsoleRecommendationPresenter(
        bus, stream=stream, repeat_interval_seconds=30, clock=lambda: ticks[0]
    )
    bus.publish(Recommendation("FUEL", "Fuel low", Priority.LOW))
    ticks[0] = 2.0
    bus.publish(Recommendation("FUEL", "Fuel still low", Priority.LOW))
    ticks[0] = 3.0
    bus.publish(Recommendation("FUEL", "Return now", Priority.CRITICAL))
    presenter.close()

    output = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [item["priority"] for item in output] == ["low", "critical"]
