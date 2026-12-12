from app.payload import parse_energy, parse_telemetry


def test_energy_valid():
    e = parse_energy(b'{"voltage":230.1,"current":0.52,"power":119.6,"energy_kwh":3.21}')
    assert e == {"voltage": 230.1, "current": 0.52, "power": 119.6, "energy_kwh": 3.21}


def test_energy_partial_and_out_of_range_values_become_none():
    e = parse_energy(b'{"voltage":9999,"power":50}')
    assert e["voltage"] is None and e["power"] == 50 and e["current"] is None


def test_energy_garbage_rejected():
    for bad in (b"", b"hello", b"[]", b"{}", b'{"power":"12"}', b'{"power":true}', b'{"power":NaN}', b'{"power":-5}'):
        assert parse_energy(bad) is None, bad


def test_telemetry():
    assert parse_telemetry(b'{"rssi":-61,"uptime_s":99,"heap":210000}') == {"rssi": -61, "uptime_s": 99, "heap": 210000}
    assert parse_telemetry(b"nope") is None
    assert parse_telemetry(b'{"rssi":"x"}')["rssi"] is None
