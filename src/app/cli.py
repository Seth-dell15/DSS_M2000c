"""Command-line entry point for live and replay DSS sessions."""

import argparse
import logging
import math
import sys
from collections.abc import Sequence
from dataclasses import replace
from threading import Event

from .config import AppConfig, ConfigurationError, load_config
from .runner import SessionRunner

LOGGER = logging.getLogger(__name__)


def _non_empty_host(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("host must not be empty")
    return value


def _udp_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be an integer") from error
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return port


def _non_negative_finite_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("value must be a number") from error
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("value must be finite and non-negative")
    return number


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Run the Mirage 2000C DSS against DCS telemetry or a JSONL replay.",
    )
    commands = parser.add_subparsers(dest="mode", required=True)

    live = commands.add_parser("live", help="listen for DCS UDP telemetry")
    live.add_argument("--config", required=True, help="JSON configuration file")
    live.add_argument("--host", type=_non_empty_host, help="override UDP bind host")
    live.add_argument("--port", type=_udp_port, help="override UDP bind port")
    live.add_argument(
        "--presentation",
        choices=("console", "level1"),
        help="select console JSONL or structured level-one output",
    )
    _add_rule_overrides(live)

    replay = commands.add_parser("replay", help="replay a JSONL telemetry capture")
    replay.add_argument("--config", required=True, help="JSON configuration file")
    replay.add_argument("--input", required=True, help="JSONL capture to replay")
    replay.add_argument(
        "--presentation",
        choices=("console", "level1"),
        help="select console JSONL or structured level-one output",
    )
    _add_rule_overrides(replay)
    return parser


def _add_rule_overrides(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--bingo-fuel-kg",
        type=_non_negative_finite_float,
        help="override the configured Bingo fuel threshold",
    )
    parser.add_argument(
        "--deduplication-seconds",
        type=_non_negative_finite_float,
        help="override the recommendation repeat suppression window",
    )


def _apply_overrides(args: argparse.Namespace, config: AppConfig) -> AppConfig:
    network = config.network
    if args.mode == "live":
        network = replace(
            network,
            host=args.host if args.host is not None else network.host,
            port=args.port if args.port is not None else network.port,
        )

    fuel_rule = config.fuel_rule
    if args.bingo_fuel_kg is not None:
        fuel_rule = replace(fuel_rule, bingo_fuel_kg=args.bingo_fuel_kg)

    runtime = config.runtime
    if args.presentation is not None:
        runtime = replace(runtime, presentation=args.presentation)
    if args.deduplication_seconds is not None:
        runtime = replace(
            runtime,
            presenter_deduplication_seconds=args.deduplication_seconds,
        )

    return replace(
        config,
        network=network,
        fuel_rule=fuel_rule,
        runtime=runtime,
    )


def main(argv: Sequence[str] | None = None, *, stop_event: Event | None = None) -> int:
    """Run a CLI session; return 0 on normal completion and 1 on runtime errors."""
    args = _build_parser().parse_args(argv)
    app_logger = logging.getLogger("app")
    previous_level = app_logger.level
    previous_propagate = app_logger.propagate
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.WARNING)
    app_logger.propagate = False

    try:
        config = _apply_overrides(args, load_config(args.config))
        runner = SessionRunner(config)
        if args.mode == "live":
            runner.run_udp(stop_event)
        else:
            runner.run_replay(args.input)
        return 0
    except (ConfigurationError, OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    finally:
        app_logger.removeHandler(handler)
        app_logger.setLevel(previous_level)
        app_logger.propagate = previous_propagate
        handler.close()


if __name__ == "__main__":
    raise SystemExit(main())
