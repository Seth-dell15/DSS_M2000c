"""Structured console presentation for DSS recommendations."""

import json
import math
import sys
import time
from collections.abc import Callable
from typing import Self, TextIO

from dss.event_bus import EventBus
from dss.models import Alert, Recommendation


class ConsoleRecommendationPresenter:
    """Render DSS recommendations as compact JSON Lines console events."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        stream: TextIO | None = None,
        repeat_interval_seconds: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            isinstance(repeat_interval_seconds, bool)
            or not isinstance(repeat_interval_seconds, (int, float))
            or not math.isfinite(repeat_interval_seconds)
            or repeat_interval_seconds < 0
        ):
            raise ValueError("repeat_interval_seconds must be finite and non-negative")
        self._stream = stream if stream is not None else sys.stdout
        self._repeat_interval_seconds = float(repeat_interval_seconds)
        self._clock = clock
        self._last_presented: dict[str, tuple[float, int]] = {}
        self._unsubscribe = event_bus.subscribe(
            Recommendation, self._on_recommendation
        )

    def _on_recommendation(self, recommendation: Recommendation) -> None:
        now = self._clock()
        if not math.isfinite(now):
            raise ValueError("clock must return a finite value")

        previous = self._last_presented.get(recommendation.code)
        if previous is not None:
            previous_time, previous_priority = previous
            elapsed = now - previous_time
            is_priority_escalation = int(recommendation.priority) < previous_priority
            if (
                not is_priority_escalation
                and 0 <= elapsed < self._repeat_interval_seconds
            ):
                return

        payload = {
            "event": "recommendation",
            "code": recommendation.code,
            "priority": recommendation.priority.name.lower(),
            "severity": (
                recommendation.severity.value
                if isinstance(recommendation, Alert)
                else None
            ),
            "message": recommendation.message,
            "rationale": recommendation.rationale,
        }
        self._stream.write(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
        self._stream.flush()
        self._last_presented[recommendation.code] = (
            now,
            int(recommendation.priority),
        )

    def close(self) -> None:
        """Stop receiving events; safe to call more than once."""
        self._unsubscribe()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
