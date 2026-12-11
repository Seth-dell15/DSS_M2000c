import json
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from app.config import AppConfig, FuelRuleConfig, NetworkConfig, RuntimeConfig
from app.runner import SessionRunner
from dss.models import FlightEnvelope, FlightSnapshot, Recommendation
from telemetry import ReplayIssue

FIXTURES = Path(__file__).parent / "fixtures"


def build_config(
    *,
    port: int = 0,
    flight_envelope: FlightEnvelope | None = None,
    fuel_rule: FuelRuleConfig | None = None,
    runtime: RuntimeConfig | None = None,
) -> AppConfig:
    return AppConfig(
        network=NetworkConfig(host="127.0.0.1", port=port),
        fuel_rule=fuel_rule or FuelRuleConfig(bingo_fuel_kg=1200),
        flight_envelope=flight_envelope,
        runtime=runtime or RuntimeConfig(),
    )


def test_runner_replays_and_publishes_snapshots_and_prioritized_recommendations(
    capsys,
) -> None:
    configured_envelope = FlightEnvelope(max_gear_airspeed_kmh=550)
    runner = SessionRunner(
        build_config(flight_envelope=configured_envelope)
    )
    snapshots: list[FlightSnapshot] = []
    recommendations: list[Recommendation] = []
    runner.event_bus.subscribe(FlightSnapshot, snapshots.append)
    runner.event_bus.subscribe(Recommendation, recommendations.append)

    summary = runner.run_replay(FIXTURES / "pipeline.jsonl")
    output = [json.loads(line) for line in capsys.readouterr().out.splitlines()]

    assert summary.snapshots_processed == 2
    assert summary.recommendations_published == 2
    assert summary.input_errors == 0
    assert summary.replay_issues == ()
    assert snapshots[0].flight_envelope == FlightEnvelope(
        max_airspeed_kmh=900,
        max_gear_airspeed_kmh=500,
        max_airbrake_airspeed_kmh=600,
    )
    assert snapshots[1].flight_envelope == configured_envelope
    assert [recommendation.code for recommendation in recommendations] == [
        "GEAR_OVERSPEED",
        "BINGO_FUEL",
    ]
    assert [item["priority"] for item in output] == ["critical", "high"]


def test_runner_reports_replay_issues_and_continues_processing(caplog) -> None:
    runner = SessionRunner(build_config())

    summary = runner.run_replay(FIXTURES / "malformed.jsonl")

    assert summary.snapshots_processed == 1
    assert summary.input_errors == 2
    assert [issue.line_number for issue in summary.replay_issues] == [2, 3]
    assert all(isinstance(issue, ReplayIssue) for issue in summary.replay_issues)
    assert "Skipping invalid telemetry replay line 2" in caplog.text


def test_runner_can_publish_compact_level_one_updates(capsys) -> None:
    runner = SessionRunner(
        build_config(runtime=RuntimeConfig(presentation="level1"))
    )

    summary = runner.run_replay(FIXTURES / "pipeline.jsonl")
    updates = [json.loads(line) for line in capsys.readouterr().out.splitlines()]

    assert summary.recommendations_published == 2
    assert [update["event"] for update in updates] == [
        "level1.update",
        "level1.update",
    ]
    cards = updates[-1]["recommendations"]
    assert [card["code"] for card in cards] == ["GEAR_OVERSPEED", "BINGO_FUEL"]
    assert [card["priority"] for card in cards] == ["critical", "high"]


def test_runner_keeps_history_chronological_for_out_of_order_replay(
    tmp_path: Path,
) -> None:
    capture = tmp_path / "out-of-order.jsonl"
    records = (
        {"schema_version": 1, "timestamp": "2026-12-10T12:01:00Z", "fuel_kg": 900},
        {"schema_version": 1, "timestamp": "2026-12-10T12:00:00Z", "fuel_kg": 1200},
        {"schema_version": 1, "timestamp": "2026-12-10T12:02:00Z", "fuel_kg": 850},
    )
    capture.write_text(
        "\n".join(json.dumps(record) for record in records),
        encoding="utf-8",
    )
    runner = SessionRunner(
        build_config(
            fuel_rule=FuelRuleConfig(
                bingo_fuel_kg=0,
                sudden_fuel_drop_kg=100,
            )
        )
    )
    recommendations: list[Recommendation] = []
    runner.event_bus.subscribe(Recommendation, recommendations.append)

    summary = runner.run_replay(capture)

    assert summary.snapshots_processed == 3
    assert recommendations == []


def test_runner_live_udp_loopback_processes_frames_skips_bad_datagram_and_stops(
    capsys,
) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    runner = SessionRunner(
        build_config(
            port=port,
            fuel_rule=FuelRuleConfig(bingo_fuel_kg=1000),
            runtime=RuntimeConfig(presenter_deduplication_seconds=30),
        )
    )
    stop_event = threading.Event()
    snapshots: list[FlightSnapshot] = []
    runner.event_bus.subscribe(FlightSnapshot, snapshots.append)
    first_frame = json.dumps(
        {
            "schema_version": 1,
            "timestamp": datetime.now(UTC).isoformat(),
            "fuel_kg": 900,
        }
    ).encode()
    second_frame = json.dumps(
        {
            "schema_version": 1,
            "timestamp": datetime.now(UTC).isoformat(),
            "fuel_kg": 850,
        }
    ).encode()
    sender_errors: list[str] = []

    def send_traffic() -> None:
        deadline = time.monotonic() + 5
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                while len(snapshots) < 1 and time.monotonic() < deadline:
                    sender.sendto(first_frame, ("127.0.0.1", port))
                    time.sleep(0.01)
                if len(snapshots) < 1:
                    raise TimeoutError("UDP receiver did not process the first frame")

                sender.sendto(b"{invalid-json", ("127.0.0.1", port))
                sender.sendto(second_frame, ("127.0.0.1", port))
                while len(snapshots) < 2 and time.monotonic() < deadline:
                    time.sleep(0.01)
                if len(snapshots) < 2:
                    raise TimeoutError("UDP receiver did not process the second frame")
        except OSError as error:
            sender_errors.append(str(error))
        finally:
            stop_event.set()

    sender_thread = threading.Thread(target=send_traffic)
    sender_thread.start()
    summary = runner.run_udp(stop_event)
    sender_thread.join(timeout=5)

    assert not sender_thread.is_alive()
    assert sender_errors == []
    assert [snapshot.fuel_kg for snapshot in snapshots] == [900, 850]
    assert summary.snapshots_processed == 2
    assert summary.recommendations_published == 2
    assert summary.input_errors == 1
    output = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [item["code"] for item in output] == ["BINGO_FUEL"]


def test_stop_event_already_set_returns_without_binding_udp_socket() -> None:
    runner = SessionRunner(build_config(port=0))
    stop_event = threading.Event()
    stop_event.set()

    summary = runner.run_udp(stop_event)

    assert summary.snapshots_processed == 0
    assert summary.recommendations_published == 0
    assert summary.input_errors == 0
