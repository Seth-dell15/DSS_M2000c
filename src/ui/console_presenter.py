"""Structured console presentation for DSS recommendations."""

import json
import sys
import time
from collections.abc import Callable
from typing import Self, TextIO

from dss.event_bus import EventBus
from dss.models import Alert, Recommendation

from .recommendation_deduplicator import RecommendationDeduplicator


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
        self._stream = stream if stream is not None else sys.stdout
        self._deduplicator = RecommendationDeduplicator(
            repeat_interval_seconds,
            clock=clock,
        )
        self._unsubscribe = event_bus.subscribe(
            Recommendation, self._on_recommendation
        )

    def _on_recommendation(self, recommendation: Recommendation) -> None:
        if not self._deduplicator.should_present(recommendation):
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
        self._deduplicator.mark_presented(recommendation)

    def close(self) -> None:
        """Stop receiving events; safe to call more than once."""
        self._unsubscribe()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
