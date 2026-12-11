"""Application-level composition and execution of DSS telemetry sessions."""

import logging
import signal
import threading
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Event

from dss.event_bus import EventBus
from dss.models import FlightSnapshot
from dss.rules import ConfigEnvelopeRule, RuleEngine
from telemetry import (
    DcsUdpReceiver,
    ReplayIssue,
    TelemetryFrameError,
    replay_jsonl,
)
from ui import ConsoleRecommendationPresenter, LevelOnePresenter

from .config import AppConfig

LOGGER = logging.getLogger(__name__)
_UDP_POLL_TIMEOUT_SECONDS = 0.2


@dataclass(frozen=True, slots=True)
class SessionSummary:
    snapshots_processed: int
    recommendations_published: int
    input_errors: int
    replay_issues: tuple[ReplayIssue, ...] = ()


class SessionRunner:
    """Compose the input adapter, DSS rules, event bus, and console output."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._event_bus = EventBus()
        self._rule_engine = RuleEngine(
            (config.fuel_rule.build_rule(), ConfigEnvelopeRule()),
            history_limit=config.runtime.history_limit,
            max_recommendations=config.runtime.max_recommendations,
        )
        if config.runtime.presentation == "level1":
            self._presenter = LevelOnePresenter(
                self._event_bus,
                max_recommendations=config.runtime.max_recommendations,
                repeat_interval_seconds=(
                    config.runtime.presenter_deduplication_seconds
                ),
            )
        else:
            self._presenter = ConsoleRecommendationPresenter(
                self._event_bus,
                repeat_interval_seconds=(
                    config.runtime.presenter_deduplication_seconds
                ),
            )
        self._history: list[FlightSnapshot] = []
        self._snapshots_processed = 0
        self._recommendations_published = 0
        self._closed = False
        self._started = False

    @property
    def event_bus(self) -> EventBus:
        """Expose the session bus for additional in-process consumers."""
        return self._event_bus

    def run_replay(self, path: str | Path) -> SessionSummary:
        """Replay a JSONL capture, logging bad lines and processing valid frames."""
        self._start()
        try:
            replay_result = replay_jsonl(path)
            for issue in replay_result.issues:
                LOGGER.warning(
                    "Skipping invalid telemetry replay line %d: %s",
                    issue.line_number,
                    issue.message,
                )
            for snapshot in replay_result.snapshots:
                self._process_snapshot(snapshot)
            return SessionSummary(
                snapshots_processed=self._snapshots_processed,
                recommendations_published=self._recommendations_published,
                input_errors=len(replay_result.issues),
                replay_issues=replay_result.issues,
            )
        finally:
            self.close()

    def run_udp(self, stop_event: Event | None = None) -> SessionSummary:
        """Receive until stopped, a SIGTERM arrives, or Ctrl-C is pressed."""
        self._start()
        shutdown = stop_event if stop_event is not None else Event()
        input_errors = 0

        def report_frame_error(error: TelemetryFrameError) -> None:
            nonlocal input_errors
            input_errors += 1
            LOGGER.warning("Skipping invalid UDP telemetry datagram: %s", error)

        old_sigterm_handler: object | None = None
        signal_handler_installed = False
        try:
            if (
                threading.current_thread() is threading.main_thread()
                and hasattr(signal, "SIGTERM")
            ):
                old_sigterm_handler = signal.signal(
                    signal.SIGTERM, lambda _signum, _frame: shutdown.set()
                )
                signal_handler_installed = True
            if not shutdown.is_set():
                with DcsUdpReceiver(
                    self._config.network.host,
                    self._config.network.port,
                    timeout=_UDP_POLL_TIMEOUT_SECONDS,
                    on_error=report_frame_error,
                ) as receiver:
                    while not shutdown.is_set():
                        try:
                            snapshot = receiver.receive()
                        except TimeoutError:
                            continue
                        if snapshot is not None:
                            self._process_snapshot(snapshot)
        except KeyboardInterrupt:
            shutdown.set()
        finally:
            if signal_handler_installed:
                signal.signal(signal.SIGTERM, old_sigterm_handler)
            self.close()

        return SessionSummary(
            snapshots_processed=self._snapshots_processed,
            recommendations_published=self._recommendations_published,
            input_errors=input_errors,
        )

    def close(self) -> None:
        """Unsubscribe the presenter once when the session ends."""
        if not self._closed:
            self._presenter.close()
            self._closed = True

    def _start(self) -> None:
        if self._closed:
            raise RuntimeError("session runner is already closed")
        if self._started:
            raise RuntimeError("session runner can only be run once")
        self._started = True

    def _process_snapshot(self, received: FlightSnapshot) -> None:
        snapshot = received
        if (
            snapshot.flight_envelope is None
            and self._config.flight_envelope is not None
        ):
            snapshot = replace(snapshot, flight_envelope=self._config.flight_envelope)

        current_time = _chronological_timestamp(snapshot.timestamp)
        history = tuple(
            item
            for item in self._history
            if _chronological_timestamp(item.timestamp) < current_time
        )

        self._event_bus.publish(snapshot)
        recommendations = self._rule_engine.evaluate(snapshot, history)
        for recommendation in recommendations:
            self._event_bus.publish(recommendation)
        self._snapshots_processed += 1
        self._recommendations_published += len(recommendations)

        history_times = [
            _chronological_timestamp(item.timestamp) for item in self._history
        ]
        insertion_index = bisect_right(history_times, current_time)
        self._history.insert(insertion_index, snapshot)
        del self._history[: -self._config.runtime.history_limit]


def _chronological_timestamp(value: datetime) -> datetime:
    """Return a sortable UTC timestamp; naive input timestamps are treated as UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
