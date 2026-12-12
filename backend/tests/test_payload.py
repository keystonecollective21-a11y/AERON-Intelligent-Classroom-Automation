from app.payload import parse_onoff


def test_on_off_variants():
    assert parse_onoff(b"ON") is True
    assert parse_onoff(b" off\n") is False
    assert parse_onoff("1") is True
    assert parse_onoff(b"0") is False


def test_garbage_is_ignored():
    assert parse_onoff(b"") is None
    assert parse_onoff(b"toggle") is None
    assert parse_onoff(b"\xff\xfe") is None
