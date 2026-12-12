from app.reconcile import Pending, reconcile

T = 1000.0


def run(known, observed, pending=(), now=T, reconnected=False):
    return reconcile(known, observed, list(pending), now, 10.0, reconnected)


def test_first_observation_is_baseline_not_event():
    d = run({}, {"fan1": True})
    assert d.baseline == {"fan1": True} and not d.changes


def test_unattributed_change_is_device():
    d = run({"fan1": False}, {"fan1": True})
    assert [(c.source, c.command_id) for c in d.changes] == [("device", None)]


def test_change_after_reconnect_is_labelled_device_reconnect():
    d = run({"fan1": True}, {"fan1": False}, reconnected=True)
    assert d.changes[0].source == "device_reconnect"


def test_web_command_is_confirmed_and_attributed():
    p = Pending(7, "light1", True, "web", T - 2)
    d = run({"light1": False}, {"light1": True}, [p])
    assert d.confirmed == [7] and d.changes[0].source == "web" and d.changes[0].command_id == 7


def test_no_duplicate_events_when_state_unchanged():
    assert not run({"fan1": True}, {"fan1": True}).changes


def test_command_to_current_state_confirms_without_event():
    p = Pending(8, "fan1", True, "web", T - 1)
    d = run({"fan1": True}, {"fan1": True}, [p])
    assert d.confirmed == [8] and not d.changes


def test_unconfirmed_command_times_out():
    p = Pending(9, "light2", True, "web", T - 11)
    d = run({"light2": False}, {"light2": False}, [p])
    assert d.failed == [9] and not d.changes


def test_offline_observes_nothing_but_commands_still_time_out():
    p = Pending(10, "fan1", True, "web", T - 30)
    d = run({"fan1": False}, {}, [p])
    assert d.failed == [10] and not d.changes


def test_recent_command_stays_pending():
    p = Pending(11, "fan1", True, "web", T - 3)
    d = run({"fan1": False}, {"fan1": False}, [p])
    assert not d.failed and not d.confirmed


def test_none_value_is_ignored():
    d = run({"fan1": False}, {"fan1": None})
    assert not d.changes and not d.baseline
