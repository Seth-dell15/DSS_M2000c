import json
import socket
import threading
import time
from pathlib import Path

import pytest

from app.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def write_config(path: Path, *, host: str = "127.0.0.1", port: int = 0) -> Path:
    config_path = path / "app-config.json"
    config_path.write_text(
        json.dumps(
            {
                "network": {"host": host, "port": port},
                "fuel_rule": {"bingo_fuel_kg": 1200},
                "runtime": {
                    "history_limit": 8,
                    "max_recommendations": 5,
                    "presenter_deduplication_seconds": 5,
                },
            }
        ),
        encoding="utf-8",
    )
    return config_path


def test_replay_cli_sends_only_structured_recommendations_to_stdout(
    tmp_path: Path, capsys
) -> None:
    config_path = write_config(tmp_path)

    exit_code = main(
        [
            "replay",
            "--config",
            str(config_path),
            "--input",
            str(FIXTURES / "normal_fuel_descent.jsonl"),
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    output = [json.loads(line) for line in captured.out.splitlines()]
    assert [item["code"] for item in output] == ["BINGO_FUEL"]
    assert all(item["event"] == "recommendation" for item in output)


def test_replay_cli_applies_bingo_override(tmp_path: Path, capsys) -> None:
    config_path = write_config(tmp_path)

    exit_code = main(
        [
            "replay",
            "--config",
            str(config_path),
            "--input",
            str(FIXTURES / "normal_fuel_descent.jsonl"),
            "--bingo-fuel-kg",
            "1000",
            "--deduplication-seconds",
            "0",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == ""


def test_replay_cli_can_select_level_one_output(tmp_path: Path, capsys) -> None:
    config_path = write_config(tmp_path)

    exit_code = main(
        [
            "replay",
            "--config",
            str(config_path),
            "--input",
            str(FIXTURES / "normal_fuel_descent.jsonl"),
            "--presentation",
            "level1",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    updates = [json.loads(line) for line in captured.out.splitlines()]
    assert len(updates) == 1
    assert updates[0]["event"] == "level1.update"
    assert updates[0]["position"] == "top-left"
    assert updates[0]["recommendations"][0]["code"] == "BINGO_FUEL"


def test_live_cli_accepts_udp_overrides_and_stops_cleanly(
    tmp_path: Path, capsys
) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    config_path = write_config(tmp_path, host="0.0.0.0", port=1)
    stop_event = threading.Event()
    sender_errors: list[str] = []
    frame = json.dumps(
        {
            "schema_version": 1,
            "timestamp": "2026-12-10T12:00:00Z",
            "fuel_kg": 900,
        }
    ).encode()

    def send_traffic() -> None:
        deadline = time.monotonic() + 0.6
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                while time.monotonic() < deadline:
                    sender.sendto(b"{bad-json", ("127.0.0.1", port))
                    sender.sendto(frame, ("127.0.0.1", port))
                    time.sleep(0.02)
        except OSError as error:
            sender_errors.append(str(error))
        finally:
            stop_event.set()

    sender = threading.Thread(target=send_traffic)
    sender.start()
    exit_code = main(
        [
            "live",
            "--config",
            str(config_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--bingo-fuel-kg",
            "1000",
            "--deduplication-seconds",
            "60",
        ],
        stop_event=stop_event,
    )
    sender.join(timeout=4)
    captured = capsys.readouterr()

    assert not sender.is_alive()
    assert sender_errors == []
    assert exit_code == 0
    output = [json.loads(line) for line in captured.out.splitlines()]
    assert output
    assert all(item["code"] == "BINGO_FUEL" for item in output)
    assert "Skipping invalid UDP telemetry datagram" in captured.err


def test_cli_returns_nonzero_and_reports_config_errors_on_stderr(
    tmp_path: Path, capsys
) -> None:
    exit_code = main(
        [
            "replay",
            "--config",
            str(tmp_path / "missing.json"),
            "--input",
            str(FIXTURES / "pipeline.jsonl"),
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "cannot read configuration file" in captured.err


def test_cli_uses_argparse_error_code_for_missing_arguments(
    tmp_path: Path, capsys
) -> None:
    config_path = write_config(tmp_path)

    with pytest.raises(SystemExit) as exit_info:
        main(["replay", "--config", str(config_path)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 2
    assert captured.out == ""
    assert "required: --input" in captured.err
