"""Decision-support domain models and event dispatch."""

from .event_bus import EventBus
from .models import (
    Alert,
    FlightEnvelope,
    FlightSnapshot,
    Priority,
    Recommendation,
    Severity,
    estimate_fuel_flow_kg_per_hour,
)
from .rules import BingoRule, ConfigEnvelopeRule, Rule, RuleEngine

__all__ = [
    "Alert",
    "BingoRule",
    "ConfigEnvelopeRule",
    "EventBus",
    "FlightEnvelope",
    "FlightSnapshot",
    "Priority",
    "Recommendation",
    "Rule",
    "RuleEngine",
    "Severity",
    "estimate_fuel_flow_kg_per_hour",
]
