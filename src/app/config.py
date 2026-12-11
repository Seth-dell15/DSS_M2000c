"""Validated JSON configuration for the DSS application."""

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dss.models import FlightEnvelope
from dss.rules import BingoRule


class ConfigurationError(ValueError):
    """Raised when an application configuration cannot be loaded or validated."""


def _validate_optional_non_negative_number(name: str, value: object) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigurationError(f"{name} must be a finite non-negative number")
    try:
        normalized = float(value)
    except OverflowError as error:
        raise ConfigurationError(
            f"{name} must be a finite non-negative number"
        ) from error
    if not math.isfinite(normalized) or normalized < 0:
        raise ConfigurationError(f"{name} must be a finite non-negative number")


@dataclass(frozen=True, slots=True)
class NetworkConfig:
    host: str
    port: int

    def __post_init__(self) -> None:
        if not isinstance(self.host, str) or not self.host.strip():
            raise ConfigurationError("network.host must be a non-empty string")
        if (
            isinstance(self.port, bool)
            or not isinstance(self.port, int)
            or not 0 <= self.port <= 65535
        ):
            raise ConfigurationError("network.port must be an integer from 0 to 65535")


@dataclass(frozen=True, slots=True)
class FuelRuleConfig:
    bingo_fuel_kg: float
    return_fuel_required_kg: float | None = None
    max_fuel_flow_kg_per_hour: float | None = None
    sudden_fuel_drop_kg: float | None = None

    def __post_init__(self) -> None:
        if self.bingo_fuel_kg is None:
            raise ConfigurationError("fuel_rule.bingo_fuel_kg is required")
        for field_name in (
            "bingo_fuel_kg",
            "return_fuel_required_kg",
            "max_fuel_flow_kg_per_hour",
            "sudden_fuel_drop_kg",
        ):
            value = getattr(self, field_name)
            _validate_optional_non_negative_number(field_name, value)
            if value is not None:
                object.__setattr__(self, field_name, float(value))

        if (
            self.return_fuel_required_kg is not None
            and self.bingo_fuel_kg < self.return_fuel_required_kg
        ):
            raise ConfigurationError(
                "fuel_rule.bingo_fuel_kg must be at least "
                "fuel_rule.return_fuel_required_kg"
            )

    def build_rule(self) -> BingoRule:
        """Build the domain rule with the validated configured thresholds."""
        return BingoRule(
            bingo_fuel_kg=self.bingo_fuel_kg,
            return_fuel_required_kg=self.return_fuel_required_kg,
            max_fuel_flow_kg_per_hour=self.max_fuel_flow_kg_per_hour,
            sudden_fuel_drop_kg=self.sudden_fuel_drop_kg,
        )


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    history_limit: int = 8
    max_recommendations: int = 5
    presenter_deduplication_seconds: float = 5.0
    presentation: str = "console"

    def __post_init__(self) -> None:
        for field_name in ("history_limit", "max_recommendations"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ConfigurationError(f"runtime.{field_name} must be a positive integer")

        _validate_optional_non_negative_number(
            "presenter_deduplication_seconds",
            self.presenter_deduplication_seconds,
        )
        if self.presenter_deduplication_seconds is None:
            raise ConfigurationError(
                "runtime.presenter_deduplication_seconds cannot be null"
            )
        object.__setattr__(
            self,
            "presenter_deduplication_seconds",
            float(self.presenter_deduplication_seconds),
        )
        if not isinstance(self.presentation, str) or self.presentation not in {
            "console",
            "level1",
        }:
            raise ConfigurationError(
                "runtime.presentation must be 'console' or 'level1'"
            )


@dataclass(frozen=True, slots=True)
class AppConfig:
    network: NetworkConfig
    fuel_rule: FuelRuleConfig
    flight_envelope: FlightEnvelope | None = None
    runtime: RuntimeConfig = RuntimeConfig()


def load_config(path: str | Path) -> AppConfig:
    """Load a JSON configuration file and validate all supported fields."""
    config_path = Path(path)
    if config_path.suffix.lower() in {".yaml", ".yml"}:
        raise ConfigurationError(
            "YAML configuration is not supported; use a JSON configuration file"
        )
    try:
        with config_path.open(encoding="utf-8") as config_file:
            data = json.load(config_file)
    except OSError as error:
        raise ConfigurationError(f"cannot read configuration file: {error}") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"invalid JSON configuration: {error}") from error

    root = _require_mapping(data, "configuration")
    _reject_unknown_keys(
        root, {"network", "fuel_rule", "flight_envelope", "runtime"}, "configuration"
    )
    if "network" not in root:
        raise ConfigurationError("configuration.network is required")
    if "fuel_rule" not in root:
        raise ConfigurationError("configuration.fuel_rule is required")

    network_data = _require_mapping(root["network"], "network")
    _reject_unknown_keys(network_data, {"host", "port"}, "network")
    if "host" not in network_data or "port" not in network_data:
        raise ConfigurationError("network.host and network.port are required")
    host = network_data["host"]
    port = network_data["port"]
    if not isinstance(host, str):
        raise ConfigurationError("network.host must be a non-empty string")
    if isinstance(port, bool) or not isinstance(port, int):
        raise ConfigurationError("network.port must be an integer from 0 to 65535")
    network = NetworkConfig(host=host, port=port)

    fuel_data = _require_mapping(root["fuel_rule"], "fuel_rule")
    fuel_fields = {
        "bingo_fuel_kg",
        "return_fuel_required_kg",
        "max_fuel_flow_kg_per_hour",
        "sudden_fuel_drop_kg",
    }
    _reject_unknown_keys(fuel_data, fuel_fields, "fuel_rule")
    if "bingo_fuel_kg" not in fuel_data:
        raise ConfigurationError("fuel_rule.bingo_fuel_kg is required")
    fuel_rule = FuelRuleConfig(
        bingo_fuel_kg=_required_number(
            fuel_data.get("bingo_fuel_kg"), "fuel_rule.bingo_fuel_kg"
        ),
        return_fuel_required_kg=_optional_number(
            fuel_data.get("return_fuel_required_kg"),
            "fuel_rule.return_fuel_required_kg",
        ),
        max_fuel_flow_kg_per_hour=_optional_number(
            fuel_data.get("max_fuel_flow_kg_per_hour"),
            "fuel_rule.max_fuel_flow_kg_per_hour",
        ),
        sudden_fuel_drop_kg=_optional_number(
            fuel_data.get("sudden_fuel_drop_kg"),
            "fuel_rule.sudden_fuel_drop_kg",
        ),
    )

    envelope = _parse_flight_envelope(root.get("flight_envelope"))
    runtime = _parse_runtime(root.get("runtime"))
    return AppConfig(
        network=network,
        fuel_rule=fuel_rule,
        flight_envelope=envelope,
        runtime=runtime,
    )


def _require_mapping(value: object, name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or any(
        not isinstance(key, str) for key in value
    ):
        raise ConfigurationError(f"{name} must be a JSON object with string keys")
    return value


def _reject_unknown_keys(
    value: Mapping[str, object], allowed: set[str], name: str
) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ConfigurationError(f"{name} contains unknown key(s): {', '.join(unknown)}")


def _optional_number(value: object, name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigurationError(f"{name} must be a number or null")
    try:
        number = float(value)
    except OverflowError as error:
        raise ConfigurationError(f"{name} is outside the supported numeric range") from error
    if not math.isfinite(number):
        raise ConfigurationError(f"{name} must be finite")
    return number


def _required_number(value: object, name: str) -> float:
    number = _optional_number(value, name)
    if number is None:
        raise ConfigurationError(f"{name} is required")
    return number


def _parse_flight_envelope(value: object) -> FlightEnvelope | None:
    if value is None:
        return None
    data = _require_mapping(value, "flight_envelope")
    fields = {
        "min_airspeed_kmh",
        "max_airspeed_kmh",
        "max_gear_airspeed_kmh",
        "max_airbrake_airspeed_kmh",
        "max_mach",
        "min_altitude_m",
        "max_altitude_m",
        "min_g",
        "max_g",
    }
    _reject_unknown_keys(data, fields, "flight_envelope")
    values = {
        name: _optional_number(data.get(name), f"flight_envelope.{name}")
        for name in fields
        if name in data
    }
    try:
        return FlightEnvelope(**values)
    except (TypeError, ValueError) as error:
        raise ConfigurationError(f"invalid flight_envelope: {error}") from error


def _parse_runtime(value: object) -> RuntimeConfig:
    if value is None:
        return RuntimeConfig()
    data = _require_mapping(value, "runtime")
    fields = {
        "history_limit",
        "max_recommendations",
        "presenter_deduplication_seconds",
        "presentation",
    }
    _reject_unknown_keys(data, fields, "runtime")
    history_limit = data.get("history_limit", 8)
    if isinstance(history_limit, bool) or not isinstance(history_limit, int):
        raise ConfigurationError("runtime.history_limit must be an integer")
    max_recommendations = data.get("max_recommendations", 5)
    if isinstance(max_recommendations, bool) or not isinstance(
        max_recommendations, int
    ):
        raise ConfigurationError("runtime.max_recommendations must be an integer")
    dedup_seconds = _optional_number(
        data.get("presenter_deduplication_seconds", 5.0),
        "runtime.presenter_deduplication_seconds",
    )
    if dedup_seconds is None:
        raise ConfigurationError(
            "runtime.presenter_deduplication_seconds cannot be null"
        )
    presentation = data.get("presentation", "console")
    if not isinstance(presentation, str):
        raise ConfigurationError(
            "runtime.presentation must be 'console' or 'level1'"
        )
    try:
        return RuntimeConfig(
            history_limit=history_limit,
            max_recommendations=max_recommendations,
            presenter_deduplication_seconds=dedup_seconds,
            presentation=presentation,
        )
    except ConfigurationError as error:
        raise ConfigurationError(f"invalid runtime configuration: {error}") from error
