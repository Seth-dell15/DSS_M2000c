import ast
import json
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

import pytest

from dss.event_bus import EventBus
from dss.models import Alert, Priority, Recommendation, Severity
from ui import LevelOnePresenter, LevelOneView

ROOT = Path(__file__).parents[2]


def decode_updates(stream: StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_level_one_sorts_cards_and_includes_severity_and_timestamp_age() -> None:
    bus = EventBus()
    stream = StringIO()
    now = datetime(2026, 12, 11, 12, 0, 10, tzinfo=UTC)
    presenter = LevelOnePresenter(
        bus,
        stream=stream,
        monotonic_clock=lambda: 0.0,
        wall_clock=lambda: now,
    )

    bus.publish(
        Recommendation(
            "LOW",
            "Low priority",
            priority=Priority.LOW,
            created_at=now - timedelta(seconds=7),
        )
    )
    bus.publish(
        Alert(
            "FUEL",
            "Fuel critical",
            priority=Priority.CRITICAL,
            severity=Severity.CRITICAL,
            created_at=now - timedelta(seconds=2),
            rationale="900 kg",
        )
    )
    presenter.close()

    updates = decode_updates(stream)
    assert updates[-1]["event"] == "level1.update"
    assert updates[-1]["position"] == "top-left"
    cards = updates[-1]["recommendations"]
    assert [card["code"] for card in cards] == ["FUEL", "LOW"]
    assert cards[0]["severity"] == "critical"
    assert cards[0]["priority"] == "critical"
    assert cards[0]["age_seconds"] == 2.0
    assert cards[0]["freshness"] == "dated"
    assert cards[1]["age_seconds"] == 7.0


def test_level_one_uses_shared_deduplication_and_allows_escalation() -> None:
    bus = EventBus()
    stream = StringIO()
    ticks = [1.0]
    presenter = LevelOnePresenter(
        bus,
        stream=stream,
        repeat_interval_seconds=30,
        monotonic_clock=lambda: ticks[0],
        wall_clock=lambda: datetime(2026, 12, 11, tzinfo=UTC),
    )

    bus.publish(Recommendation("GEAR", "Gear extended", Priority.LOW))
    ticks[0] = 2.0
    bus.publish(Recommendation("GEAR", "Still extended", Priority.LOW))
    ticks[0] = 3.0
    bus.publish(Recommendation("GEAR", "Overspeed", Priority.CRITICAL))
    presenter.close()

    updates = decode_updates(stream)
    assert len(updates) == 2
    cards = updates[-1]["recommendations"]
    assert cards[0]["message"] == "Overspeed"
    assert cards[0]["priority"] == "critical"
    assert cards[0]["freshness"] == "unknown"
    assert cards[0]["age_seconds"] is None


def test_level_one_does_not_infer_expiration_or_telemetry_freshness() -> None:
    bus = EventBus()
    now = [datetime(2026, 12, 11, tzinfo=UTC)]
    presenter = LevelOnePresenter(
        bus,
        stream=StringIO(),
        wall_clock=lambda: now[0],
        monotonic_clock=lambda: 0.0,
    )
    bus.publish(Recommendation("BINGO", "Return", created_at=now[0]))

    now[0] += timedelta(days=1)
    card = presenter.view().recommendations[0]
    presenter.close()

    assert card.code == "BINGO"
    assert card.age_seconds == 86400
    assert card.freshness == "dated"


def test_level_one_supports_a_headless_custom_renderer() -> None:
    class CapturingRenderer:
        def __init__(self) -> None:
            self.views: list[LevelOneView] = []

        def render(self, view: LevelOneView) -> None:
            self.views.append(view)

    bus = EventBus()
    renderer = CapturingRenderer()
    presenter = LevelOnePresenter(
        bus,
        renderer=renderer,
        monotonic_clock=lambda: 0.0,
    )
    bus.publish(Recommendation("TEST", "Companion payload"))
    presenter.close()

    assert len(renderer.views) == 1
    assert renderer.views[0].recommendations[0].code == "TEST"
    assert renderer.views[0].position == "top-left"


def test_level_one_respects_card_limit_and_rejects_invalid_limit() -> None:
    bus = EventBus()
    stream = StringIO()
    presenter = LevelOnePresenter(
        bus,
        stream=stream,
        max_recommendations=2,
        monotonic_clock=lambda: 0.0,
    )
    bus.publish(Recommendation("LOW", "Low", Priority.LOW))
    bus.publish(Recommendation("NORMAL", "Normal", Priority.NORMAL))
    bus.publish(Recommendation("HIGH", "High", Priority.HIGH))
    presenter.close()

    cards = decode_updates(stream)[-1]["recommendations"]
    assert [card["code"] for card in cards] == ["HIGH", "NORMAL"]
    with pytest.raises(ValueError, match="positive integer"):
        LevelOnePresenter(bus, max_recommendations=0)


def test_ui_uses_only_output_models_and_never_imports_dss_rules_or_outer_layers() -> None:
    forbidden_roots = {"app", "telemetry"}
    for source_file in (ROOT / "src" / "ui").rglob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".", 1)[0] for alias in node.names}
                assert not roots.intersection(forbidden_roots), source_file
                assert "dss.rules" not in {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                assert root not in forbidden_roots, source_file
                assert node.module != "dss.rules", source_file

    dss_sources = (ROOT / "src" / "dss").rglob("*.py")
    for source_file in dss_sources:
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert "ui" not in {
                    alias.name.split(".", 1)[0] for alias in node.names
                }, source_file
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] != "ui", source_file
