from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.schedule import GRACE_S, Sched, ScheduleIn, days_to_mask, describe_days, evaluate, mask_to_days, next_daily_run

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc
EVERY = 127
# Monday 2026-10-19 08:00 IST
MON_8 = datetime(2026, 10, 19, 8, 0, tzinfo=IST)


def daily(t=time(8, 0), days=EVERY, last=None):
    return Sched(1, "fan1", True, "daily", t, days, None, last)


def once(run_at, last=None):
    return Sched(2, "fan1", False, "once", None, EVERY, run_at, last)


def test_daily_fires_inside_grace_window():
    assert evaluate(daily(), MON_8 + timedelta(seconds=10), IST) == ("fire", MON_8)


def test_daily_does_not_fire_early():
    assert evaluate(daily(), MON_8 - timedelta(seconds=1), IST) is None


def test_daily_does_not_fire_late_after_downtime():
    assert evaluate(daily(), MON_8 + timedelta(seconds=GRACE_S + 1), IST) is None


def test_daily_fires_only_once_per_instant():
    now = MON_8 + timedelta(seconds=20)
    assert evaluate(daily(last=MON_8 + timedelta(seconds=5)), now, IST) is None


def test_daily_fires_again_next_day():
    tomorrow = MON_8 + timedelta(days=1, seconds=5)
    assert evaluate(daily(last=MON_8 + timedelta(seconds=5)), tomorrow, IST)[0] == "fire"


def test_daily_respects_weekdays():
    weekdays_only = days_to_mask([0, 1, 2, 3, 4])
    sat = datetime(2026, 10, 24, 8, 0, 5, tzinfo=IST)
    assert evaluate(daily(days=weekdays_only), sat, IST) is None
    assert evaluate(daily(days=weekdays_only), MON_8 + timedelta(seconds=5), IST)[0] == "fire"


def test_daily_uses_server_timezone_not_utc():
    # 08:00 IST is 02:30 UTC
    assert evaluate(daily(), datetime(2026, 10, 19, 2, 30, 5, tzinfo=UTC), IST)[0] == "fire"
    assert evaluate(daily(), datetime(2026, 10, 19, 8, 0, 5, tzinfo=UTC), IST) is None


def test_timer_fires_then_never_again():
    t = once(MON_8)
    assert evaluate(t, MON_8 + timedelta(seconds=5), IST)[0] == "fire"
    assert evaluate(once(MON_8, last=MON_8 + timedelta(seconds=5)), MON_8 + timedelta(seconds=30), IST) is None


def test_timer_not_due_yet():
    assert evaluate(once(MON_8), MON_8 - timedelta(seconds=30), IST) is None


def test_timer_missed_after_long_downtime_is_not_fired_late():
    assert evaluate(once(MON_8), MON_8 + timedelta(hours=3), IST)[0] == "missed"


def test_next_daily_run():
    nxt = next_daily_run(time(8, 0), days_to_mask([0]), MON_8 + timedelta(hours=1), IST)
    assert nxt.astimezone(IST) == MON_8 + timedelta(days=7)


def test_day_helpers():
    assert mask_to_days(days_to_mask([0, 2, 6])) == [0, 2, 6]
    assert describe_days(127) == "Every day"
    assert describe_days(days_to_mask([0, 1, 2, 3, 4])) == "Mon-Fri"
    assert describe_days(days_to_mask([0, 2])) == "Mon, Wed"


def test_valid_inputs():
    d = ScheduleIn(device_ids=["fan1"], state=True, kind="daily", time="07:30", days=[0, 1])
    assert d.parsed_time() == time(7, 30)
    assert ScheduleIn(device_ids=["fan1"], state=False, kind="timer", in_minutes=30).in_minutes == 30


@pytest.mark.parametrize("bad", [
    dict(kind="daily", time="7:30", days=[0]),
    dict(kind="daily", time="25:00", days=[0]),
    dict(kind="daily", time="07:30"),
    dict(kind="daily", time="07:30", days=[]),
    dict(kind="daily", time="07:30", days=[7]),
    dict(kind="timer"),
    dict(kind="timer", in_minutes=0),
    dict(kind="timer", in_minutes=5000),
    dict(kind="weekly", time="07:30", days=[0]),
])
def test_invalid_inputs_rejected(bad):
    with pytest.raises(ValidationError):
        ScheduleIn(device_ids=["fan1"], state=True, **bad)


def test_needs_at_least_one_device():
    with pytest.raises(ValidationError):
        ScheduleIn(device_ids=[], state=True, kind="timer", in_minutes=5)
