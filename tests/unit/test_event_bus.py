from dataclasses import dataclass
from datetime import datetime

import pytest

from dss.event_bus import EventBus
from dss.models import Alert, FlightSnapshot, Priority, Recommendation


@dataclass(frozen=True)
class BaseEvent:
    value: int


@dataclass(frozen=True)
class ChildEvent(BaseEvent):
    pass


def test_event_bus_publishes_flight_snapshots() -> None:
    bus = EventBus()
    received: list[FlightSnapshot] = []
    bus.subscribe(FlightSnapshot, received.append)
    snapshot = FlightSnapshot(timestamp=datetime(2026, 1, 1))

    bus.publish(snapshot)

    assert received == [snapshot]


def test_event_bus_dispatches_to_typed_and_base_subscribers() -> None:
    bus = EventBus()
    received: list[object] = []
    bus.subscribe(BaseEvent, received.append)
    bus.subscribe(ChildEvent, received.append)
    event = ChildEvent(1)

    bus.publish(event)

    assert received == [event, event]


def test_event_bus_publishes_recommendations_and_alerts_to_base_subscribers() -> None:
    bus = EventBus()
    received: list[Recommendation] = []
    bus.subscribe(Recommendation, received.append)
    alert = Alert("FUEL", "Return to base", Priority.CRITICAL)

    bus.publish(alert)

    assert received == [alert]


def test_unsubscribe_is_idempotent_and_does_not_affect_other_subscriptions() -> None:
    bus = EventBus()
    received: list[int] = []
    unsubscribe = bus.subscribe(BaseEvent, lambda event: received.append(event.value))
    bus.subscribe(BaseEvent, lambda event: received.append(event.value * 10))

    unsubscribe()
    unsubscribe()
    bus.publish(BaseEvent(2))

    assert received == [20]


def test_handler_errors_are_visible_to_publisher() -> None:
    bus = EventBus()

    def fail(_event: BaseEvent) -> None:
        raise RuntimeError("handler failed")

    bus.subscribe(BaseEvent, fail)

    with pytest.raises(RuntimeError, match="handler failed"):
        bus.publish(BaseEvent(1))
