import ast
import json
from pathlib import Path

import pytest

from app.config import (
    AppConfig,
    ConfigurationError,
    FuelRuleConfig,
    NetworkConfig,
    RuntimeConfig,
    load_config,
)
from dss.models import FlightEnvelope
from dss.rules import BingoRule

ROOT = Path(__file__).parents[2]
BASE_CONFIG = {
    "network": {"host": "127.0.0.1", "port": 7778},
    "fuel_rule": {"bingo_fuel_kg": 1200},
}


def write_config(tmp_path: Path, data: object) -> Path:
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(data), encoding="utf-8")
    return config_path


def test_loads_minimal_configuration_without_inventing_flight_limits(
    tmp_path: Path,
) -> None:
    config = load_config(write_config(tmp_path, BASE_CONFIG))

    assert config == AppConfig(
        network=NetworkConfig(host="127.0.0.1", port=7778),
        fuel_rule=FuelRuleConfig(bingo_fuel_kg=1200),
        flight_envelope=None,
        runtime=RuntimeConfig(),
    )
    assert isinstance(config.fuel_rule.build_rule(), BingoRule)


def test_loads_explicit_thresholds_envelope_and_runtime_settings(
    tmp_path: Path,
) -> None:
    data = {
        **BASE_CONFIG,
        "fuel_rule": {
            "bingo_fuel_kg": 1200,
            "return_fuel_required_kg": 900,
            "max_fuel_flow_kg_per_hour": 950,
            "sudden_fuel_drop_kg": 100,
        },
        "flight_envelope": {
            "max_airspeed_kmh": 900,
            "max_gear_airspeed_kmh": 500,
            "max_airbrake_airspeed_kmh": 600,
        },
        "runtime": {
            "history_limit": 12,
            "max_recommendations": 3,
            "presenter_deduplication_seconds": 2.5,
            "presentation": "level1",
        },
    }

    config = load_config(write_config(tmp_path, data))

    assert config.fuel_rule.bingo_fuel_kg == 1200
    assert config.flight_envelope == FlightEnvelope(
        max_airspeed_kmh=900,
        max_gear_airspeed_kmh=500,
        max_airbrake_airspeed_kmh=600,
    )
    assert config.runtime == RuntimeConfig(
        history_limit=12,
        max_recommendations=3,
        presenter_deduplication_seconds=2.5,
        presentation="level1",
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "network is required"),
        (
            {"network": {"host": "127.0.0.1", "port": 7000}},
            "fuel_rule is required",
        ),
        (
            {
                **BASE_CONFIG,
                "network": {"host": "127.0.0.1", "port": True},
            },
            "network.port",
        ),
        (
            {
                **BASE_CONFIG,
                "network": {"host": "127.0.0.1", "port": 65536},
            },
            "network.port",
        ),
        (
            {**BASE_CONFIG, "fuel_rule": {"bingo_fuel_kg": None}},
            "bingo_fuel_kg",
        ),
        (
            {**BASE_CONFIG, "fuel_rule": {"bingo_fuel_kg": -1}},
            "bingo_fuel_kg",
        ),
        (
            {
                **BASE_CONFIG,
                "fuel_rule": {
                    "bingo_fuel_kg": 800,
                    "return_fuel_required_kg": 900,
                },
            },
            "at least",
        ),
        (
            {
                **BASE_CONFIG,
                "flight_envelope": {
                    "min_airspeed_kmh": 700,
                    "max_airspeed_kmh": 600,
                },
            },
            "invalid flight_envelope",
        ),
        (
            {
                **BASE_CONFIG,
                "runtime": {"history_limit": 0},
            },
            "history_limit",
        ),
        (
            {
                **BASE_CONFIG,
                "runtime": {"presenter_deduplication_seconds": -1},
            },
            "presenter_deduplication_seconds",
        ),
        (
            {**BASE_CONFIG, "runtime": {"presentation": "overlay"}},
            "runtime.presentation",
        ),
        ({**BASE_CONFIG, "unexpected": True}, "unknown key"),
    ],
)
def test_rejects_invalid_configuration_values(
    tmp_path: Path, data: object, message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(write_config(tmp_path, data))


def test_reports_invalid_json_and_missing_file(tmp_path: Path) -> None:
    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text("{", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="invalid JSON"):
        load_config(invalid_json)
    with pytest.raises(ConfigurationError, match="cannot read"):
        load_config(tmp_path / "missing.json")


def test_yaml_is_not_accepted_without_a_declared_yaml_dependency(
    tmp_path: Path,
) -> None:
    with pytest.raises(ConfigurationError, match="YAML configuration is not supported"):
        load_config(tmp_path / "config.yaml")


def test_dss_has_no_import_dependency_on_adapter_or_app_layers() -> None:
    forbidden_roots = {"telemetry", "ui", "app"}
    for source_file in (ROOT / "src" / "dss").rglob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots = {alias.name.split(".", 1)[0] for alias in node.names}
                assert not imported_roots.intersection(forbidden_roots), source_file
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                assert root not in forbidden_roots, source_file
