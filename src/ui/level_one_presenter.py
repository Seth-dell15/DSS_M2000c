"""Headless, structured level-one recommendation presentation."""

import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol, Self, TextIO

from dss.event_bus import EventBus
from dss.models import Alert, Recommendation

from .recommendation_deduplicator import RecommendationDeduplicator


@dataclass(frozen=True, slots=True)
class LevelOneCard:
    code: str
    priority: str
    severity: str | None
    message: str
    rationale: str
    created_at: str | None
    age_seconds: float | None
    freshness: str


@dataclass(frozen=True, slots=True)
class LevelOneView:
    position: str
    generated_at: str
    recommendations: tuple[LevelOneCard, ...]


class LevelOneRenderer(Protocol):
    def render(self, view: LevelOneView) -> None: ...


class JsonLinesLevelOneRenderer:
    """Serialize level-one view updates for a companion UI or test harness."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream if stream is not None else sys.stdout

    def render(self, view: LevelOneView) -> None:
        payload = {
            "event": "level1.update",
            "position": view.position,
            "generated_at": view.generated_at,
            "recommendations": [
                {
                    "code": card.code,
                    "priority": card.priority,
                    "severity": card.severity,
                    "message": card.message,
                    "rationale": card.rationale,
                    "created_at": card.created_at,
                    "age_seconds": card.age_seconds,
                    "freshness": card.freshness,
                }
                for card in view.recommendations
            ],
        }
        self._stream.write(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
        self._stream.flush()


class LevelOnePresenter:
    """Present recent recommendations as a compact, priority-sorted view."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        renderer: LevelOneRenderer | None = None,
        stream: TextIO | None = None,
        max_recommendations: int = 5,
        repeat_interval_seconds: float = 5.0,
        monotonic_clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if (
            isinstance(max_recommendations, bool)
            or not isinstance(max_recommendations, int)
            or max_recommendations < 1
        ):
            raise ValueError("max_recommendations must be a positive integer")
        if renderer is not None and stream is not None:
            raise ValueError("provide either renderer or stream, not both")
        self._renderer = (
            renderer
            if renderer is not None
            else JsonLinesLevelOneRenderer(stream)
        )
        self._max_recommendations = max_recommendations
        self._wall_clock = wall_clock
        self._deduplicator = RecommendationDeduplicator(
            repeat_interval_seconds,
            clock=monotonic_clock,
        )
        self._recommendations: dict[str, Recommendation] = {}
        self._unsubscribe = event_bus.subscribe(
            Recommendation, self._on_recommendation
        )

    def _on_recommendation(self, recommendation: Recommendation) -> None:
        if not self._deduplicator.should_present(recommendation):
            return
        self._recommendations[recommendation.code] = recommendation
        view = self.view()
        visible_codes = {card.code for card in view.recommendations}
        self._recommendations = {
            code: item
            for code, item in self._recommendations.items()
            if code in visible_codes
        }
        self._renderer.render(view)
        self._deduplicator.mark_presented(recommendation)

    def view(self) -> LevelOneView:
        """Return the current compact state with age recalculated at read time."""
        now = self._wall_clock()
        if not isinstance(now, datetime):
            raise TypeError("wall_clock must return a datetime")
        now_utc = _as_utc(now)
        recommendations = sorted(
            self._recommendations.values(),
            key=lambda recommendation: int(recommendation.priority),
        )[: self._max_recommendations]
        cards = tuple(
            _make_card(recommendation, now_utc)
            for recommendation in recommendations
        )
        return LevelOneView(
            position="top-left",
            generated_at=_format_timestamp(now_utc),
            recommendations=cards,
        )

    def close(self) -> None:
        """Stop receiving events; safe to call more than once."""
        self._unsubscribe()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _make_card(
    recommendation: Recommendation, now: datetime
) -> LevelOneCard:
    created_at = recommendation.created_at
    if created_at is None:
        created_at_text = None
        age_seconds = None
        freshness = "unknown"
    else:
        created_utc = _as_utc(created_at)
        age_seconds = round((now - created_utc).total_seconds(), 3)
        freshness = "future_timestamp" if age_seconds < 0 else "dated"
        created_at_text = _format_timestamp(created_utc)

    return LevelOneCard(
        code=recommendation.code,
        priority=recommendation.priority.name.lower(),
        severity=(
            recommendation.severity.value
            if isinstance(recommendation, Alert)
            else None
        ),
        message=recommendation.message,
        rationale=recommendation.rationale,
        created_at=created_at_text,
        age_seconds=age_seconds,
        freshness=freshness,
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _format_timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")
