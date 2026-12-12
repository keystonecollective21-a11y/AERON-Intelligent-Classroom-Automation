"""Pure decision logic: turn 'what the ESP32 reports now' into confirmed events.

No I/O here so it can be unit-tested. The MQTT bridge applies the Decision to Neon.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Pending:
    id: int
    device_id: str
    requested_state: bool
    source: str
    requested_at: float  # epoch seconds


@dataclass(frozen=True)
class StateChange:
    device_id: str
    previous: bool
    new: bool
    source: str
    command_id: int | None


@dataclass
class Decision:
    baseline: dict = field(default_factory=dict)   # first-ever observation: store, no event
    changes: list = field(default_factory=list)    # confirmed transitions -> device_events
    confirmed: list = field(default_factory=list)  # command ids
    failed: list = field(default_factory=list)     # command ids


def reconcile(known, observed, pending, now, timeout_s, recently_reconnected=False) -> Decision:
    """known/observed: {device_id: bool|None}. observed is empty when the ESP32 is offline."""
    d = Decision()
    queue = sorted(pending, key=lambda p: (p.requested_at, p.id))
    resolved: set = set()

    for dev, new in observed.items():
        if new is None:
            continue
        prev = known.get(dev)
        if prev is None:
            d.baseline[dev] = bool(new)
            continue
        new = bool(new)
        match = next((p for p in queue if p.device_id == dev and p.requested_state == new and p.id not in resolved), None)
        if prev != new:
            if match:
                resolved.add(match.id)
                d.confirmed.append(match.id)
                d.changes.append(StateChange(dev, prev, new, match.source, match.id))
            else:
                source = "device_reconnect" if recently_reconnected else "device"
                d.changes.append(StateChange(dev, prev, new, source, None))
        elif match:
            # Device was already in the requested state: command succeeded, nothing changed.
            resolved.add(match.id)
            d.confirmed.append(match.id)

    for p in queue:
        if p.id not in resolved and now - p.requested_at > timeout_s:
            d.failed.append(p.id)
    return d
