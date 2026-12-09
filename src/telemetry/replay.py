"""Replay JSON Lines telemetry captures without a DCS connection."""

from dataclasses import dataclass
from pathlib import Path

from dss.models import FlightSnapshot

from .frame_parser import TelemetryFrameError, parse_dcs_frame


@dataclass(frozen=True, slots=True)
class ReplayIssue:
    line_number: int
    message: str


@dataclass(frozen=True, slots=True)
class ReplayResult:
    snapshots: tuple[FlightSnapshot, ...]
    issues: tuple[ReplayIssue, ...]


def replay_jsonl(path: str | Path) -> ReplayResult:
    """Load valid snapshots and retain per-line errors from a JSONL capture."""
    snapshots: list[FlightSnapshot] = []
    issues: list[ReplayIssue] = []

    with Path(path).open("rb") as capture:
        for line_number, raw_line in enumerate(capture, start=1):
            if not raw_line.strip():
                continue
            try:
                snapshots.append(parse_dcs_frame(raw_line))
            except TelemetryFrameError as error:
                issues.append(ReplayIssue(line_number, str(error)))

    return ReplayResult(tuple(snapshots), tuple(issues))
