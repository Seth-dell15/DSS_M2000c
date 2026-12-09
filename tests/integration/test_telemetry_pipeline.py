import json
import socket
from pathlib import Path

import pytest

from dss.event_bus import EventBus
from dss.models import Alert, FlightSnapshot, Priority, Recommendation
from dss.rules import BingoRule, ConfigEnvelopeRule, RuleEngine
from telemetry import DcsUdpReceiver, TelemetryFrameError, parse_dcs_frame, replay_jsonl

FIXTURES = Path(__file__).parent / "fixtures"


def test_jsonl_replay_retains_valid_and_incomplete_snapshots() -> None:
    result = replay_jsonl(FIXTURES / "pipeline.jsonl")

    assert result.issues == ()
    assert len(result.snapshots) == 2
    first, incomplete = result.snapshots
    assert isinstance(first, FlightSnapshot)
    assert first.fuel_kg == 1150
    assert first.flight_envelope is not None
    assert first.flight_envelope.max_gear_airspeed_kmh == 500
    assert incomplete.fuel_kg is None
    assert incomplete.gear_down is None


def test_jsonl_replay_skips_corrupt_lines_and_reports_line_numbers() -> None:
    result = replay_jsonl(FIXTURES / "malformed.jsonl")

    assert len(result.snapshots) == 1
    assert [issue.line_number for issue in result.issues] == [2, 3]
    assert "invalid JSON" in result.issues[0].message
    assert "fuel_kg" in result.issues[1].message


def test_malformed_and_wrongly_typed_frames_are_rejected() -> None:
    for frame in (
        "{broken",
        json.dumps({"schema_version": 1, "timestamp": "bad-date"}),
        json.dumps(
            {
                "schema_version": 1,
                "timestamp": "2026-12-09T11:00:00Z",
                "gear_down": "false",
            }
        ),
    ):
        with pytest.raises(TelemetryFrameError):
            parse_dcs_frame(frame)


def test_replayed_snapshot_flows_through_rules_and_event_bus_in_priority_order() -> None:
    snapshot = replay_jsonl(FIXTURES / "pipeline.jsonl").snapshots[0]
    engine = RuleEngine(
        (BingoRule(bingo_fuel_kg=1200), ConfigEnvelopeRule()),
    )
    bus = EventBus()
    received_snapshots: list[FlightSnapshot] = []
    received_recommendations: list[Recommendation] = []
    bus.subscribe(FlightSnapshot, received_snapshots.append)
    bus.subscribe(Recommendation, received_recommendations.append)

    bus.publish(snapshot)
    recommendations = engine.evaluate(snapshot)
    for recommendation in recommendations:
        bus.publish(recommendation)

    assert received_snapshots == [snapshot]
    assert all(isinstance(item, Alert) for item in received_recommendations)
    assert [item.code for item in received_recommendations] == [
        "GEAR_OVERSPEED",
        "BINGO_FUEL",
    ]
    assert [item.priority for item in received_recommendations] == [
        Priority.CRITICAL,
        Priority.HIGH,
    ]


def test_udp_receiver_skips_corrupt_datagram_and_receives_next_snapshot() -> None:
    errors: list[TelemetryFrameError] = []
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with DcsUdpReceiver(
            "127.0.0.1", 0, timeout=1.0, on_error=errors.append
        ) as receiver:
            sender.sendto(b"{bad-json", receiver.local_address)
            assert receiver.receive() is None
            sender.sendto(
                b'{"schema_version":1,"timestamp":"2026-12-09T11:00:00Z","fuel_kg":900}',
                receiver.local_address,
            )

            snapshot = receiver.receive()

        assert snapshot is not None
        assert snapshot.fuel_kg == 900
        assert len(errors) == 1
    finally:
        sender.close()
