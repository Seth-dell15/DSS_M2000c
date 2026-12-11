import json
from pathlib import Path

from app.config import AppConfig, FuelRuleConfig, NetworkConfig
from app.runner import SessionRunner
from dss.models import FlightSnapshot
from telemetry import parse_dcs_frame

FIXTURE = Path(__file__).parent / "fixtures" / "dcs_export_simulated.jsonl"


def test_simulated_export_frames_match_contract_and_parse_as_snapshots() -> None:
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2

    snapshots = []
    for line in lines:
        frame = json.loads(line)
        assert frame["schema_version"] == 1
        assert isinstance(frame["timestamp"], str)
        assert all(
            isinstance(value, (int, float))
            for key, value in frame.items()
            if key not in {"schema_version", "timestamp"}
        )
        snapshot = parse_dcs_frame(line)
        assert isinstance(snapshot, FlightSnapshot)
        snapshots.append(snapshot)

    assert snapshots[0].fuel_kg == 1500
    assert snapshots[0].indicated_airspeed_kmh == 468
    assert snapshots[0].gear_down is None
    assert snapshots[0].flight_envelope is None


def test_simulated_export_jsonl_runs_through_session_runner(capsys) -> None:
    runner = SessionRunner(
        AppConfig(
            network=NetworkConfig(host="127.0.0.1", port=7778),
            fuel_rule=FuelRuleConfig(bingo_fuel_kg=900),
        )
    )

    summary = runner.run_replay(FIXTURE)

    assert summary.snapshots_processed == 2
    assert summary.input_errors == 0
    assert summary.recommendations_published == 1
    assert '"code":"BINGO_FUEL"' in capsys.readouterr().out
