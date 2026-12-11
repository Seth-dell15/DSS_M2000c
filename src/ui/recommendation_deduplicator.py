"""Shared recommendation repeat suppression for UI presenters."""

import math
import time
from collections.abc import Callable

from dss.models import Recommendation


class RecommendationDeduplicator:
    """Suppress repeated codes while allowing priority escalations immediately."""

    def __init__(
        self,
        repeat_interval_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            isinstance(repeat_interval_seconds, bool)
            or not isinstance(repeat_interval_seconds, (int, float))
            or not math.isfinite(repeat_interval_seconds)
            or repeat_interval_seconds < 0
        ):
            raise ValueError("repeat_interval_seconds must be finite and non-negative")
        self._repeat_interval_seconds = float(repeat_interval_seconds)
        self._clock = clock
        self._last_presented: dict[str, tuple[float, int]] = {}
        self._pending: dict[str, tuple[float, int]] = {}

    def should_present(self, recommendation: Recommendation) -> bool:
        now = self._clock()
        if not math.isfinite(now):
            raise ValueError("clock must return a finite value")

        self._pending.pop(recommendation.code, None)
        previous = self._last_presented.get(recommendation.code)
        if previous is not None:
            previous_time, previous_priority = previous
            elapsed = now - previous_time
            is_priority_escalation = int(recommendation.priority) < previous_priority
            if (
                not is_priority_escalation
                and 0 <= elapsed < self._repeat_interval_seconds
            ):
                return False
        self._pending[recommendation.code] = (
            now,
            int(recommendation.priority),
        )
        return True

    def mark_presented(self, recommendation: Recommendation) -> None:
        try:
            presented_at = self._pending.pop(recommendation.code)
        except KeyError as error:
            raise RuntimeError("recommendation was not approved for presentation") from error
        self._last_presented[recommendation.code] = (
            presented_at[0],
            presented_at[1],
        )
