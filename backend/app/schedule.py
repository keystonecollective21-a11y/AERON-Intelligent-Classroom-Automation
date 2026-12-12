"""Pure schedule logic (no I/O) so it can be unit-tested.

A daily schedule fires at most once per scheduled instant, only inside a short grace window
after that instant. A 'once' schedule (a timer) fires when its run_at has passed; if the
backend was down for longer than the grace window it is reported as missed, never fired late.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator, model_validator

GRACE_S = 120
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


@dataclass(frozen=True)
class Sched:
    id: int
    device_id: str
    requested_state: bool
    kind: str                       # 'daily' | 'once'
    time_of_day: time | None
    days: int                       # bitmask, bit0 = Monday
    run_at: datetime | None         # aware
    last_fired_at: datetime | None  # aware


def days_to_mask(days) -> int:
    mask = 0
    for d in days:
        mask |= 1 << d
    return mask


def mask_to_days(mask: int) -> list[int]:
    return [i for i in range(7) if mask & (1 << i)]


def describe_days(mask: int) -> str:
    days = mask_to_days(mask)
    if len(days) == 7:
        return "Every day"
    if days == [0, 1, 2, 3, 4]:
        return "Mon-Fri"
    if days == [5, 6]:
        return "Sat-Sun"
    return ", ".join(DAY_NAMES[d] for d in days)


def evaluate(s: Sched, now: datetime, tz: ZoneInfo):
    """Returns ('fire', scheduled_instant) | ('missed', scheduled_instant) | None. `now` must be aware."""
    if s.kind == "once":
        if s.run_at is None or s.last_fired_at is not None or s.run_at > now:
            return None
        return ("fire" if (now - s.run_at).total_seconds() <= GRACE_S else "missed", s.run_at)

    if s.kind == "daily" and s.time_of_day is not None:
        local = now.astimezone(tz)
        if not s.days & (1 << local.weekday()):
            return None
        due = datetime.combine(local.date(), s.time_of_day, tzinfo=tz)
        if due > local or (local - due).total_seconds() > GRACE_S:
            return None
        if s.last_fired_at is not None and s.last_fired_at >= due:
            return None
        return ("fire", due)
    return None


def next_daily_run(time_of_day: time, mask: int, now: datetime, tz: ZoneInfo) -> datetime | None:
    """Next instant a daily schedule will fire (for display)."""
    local = now.astimezone(tz)
    for offset in range(8):
        day: date = local.date() + timedelta(days=offset)
        if not mask & (1 << day.weekday()):
            continue
        cand = datetime.combine(day, time_of_day, tzinfo=tz)
        if cand > local:
            return cand.astimezone(timezone.utc)
    return None


class ScheduleIn(BaseModel):
    """Request body for creating schedules. `kind` is 'daily' (time + days) or 'timer' (in_minutes)."""
    device_ids: list[str] = Field(min_length=1, max_length=10)
    state: bool
    kind: str
    time: str | None = None
    days: list[int] | None = None
    in_minutes: int | None = Field(default=None, ge=1, le=1440)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("daily", "timer"):
            raise ValueError("kind must be 'daily' or 'timer'")
        return v

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if v is not None and (not v or any((not isinstance(d, int)) or d < 0 or d > 6 for d in v)):
            raise ValueError("days must be numbers 0 (Mon) to 6 (Sun)")
        return v

    @model_validator(mode="after")
    def _combo(self):
        if self.kind == "daily":
            if not self.time or not _HHMM.match(self.time):
                raise ValueError("time must look like 07:30")
            if not self.days:
                raise ValueError("choose at least one day")
        else:
            if self.in_minutes is None:
                raise ValueError("in_minutes is required for a timer")
        return self

    def parsed_time(self) -> time:
        h, m = self.time.split(":")
        return time(int(h), int(m))
