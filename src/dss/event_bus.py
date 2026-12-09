"""Synchronous, in-process event dispatch for DSS domain events."""

from collections.abc import Callable
from typing import TypeVar, cast

EventT = TypeVar("EventT")
Handler = Callable[[object], None]


class EventBus:
    """Dispatch events to subscribers registered for their concrete or base type."""

    def __init__(self) -> None:
        self._subscribers: dict[
            type[object], list[tuple[object, Handler]]
        ] = {}

    def subscribe(
        self, event_type: type[EventT], handler: Callable[[EventT], None]
    ) -> Callable[[], None]:
        token = object()
        erased_handler = cast(Handler, handler)
        self._subscribers.setdefault(event_type, []).append((token, erased_handler))

        def unsubscribe() -> None:
            subscriptions = self._subscribers.get(event_type)
            if subscriptions is None:
                return
            subscriptions[:] = [
                (registered_token, registered_handler)
                for registered_token, registered_handler in subscriptions
                if registered_token is not token
            ]
            if not subscriptions:
                del self._subscribers[event_type]

        return unsubscribe

    def publish(self, event: object) -> None:
        handlers = tuple(
            handler
            for event_type in type(event).__mro__
            for _, handler in self._subscribers.get(event_type, ())
        )
        for handler in handlers:
            handler(event)
