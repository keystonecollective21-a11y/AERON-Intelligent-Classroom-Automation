-- Aeron schema. Applied by migrate.py (tracked in schema_migrations).

CREATE TABLE IF NOT EXISTS devices (
  id         text PRIMARY KEY,
  name       text NOT NULL,
  kind       text NOT NULL CHECK (kind IN ('fan', 'light')),
  created_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO devices (id, name, kind) VALUES
  ('fan1',   'Fan 1',   'fan'),
  ('light1', 'Light 1', 'light'),
  ('light2', 'Light 2', 'light')
ON CONFLICT (id) DO NOTHING;

-- Latest CONFIRMED state reported by the ESP32 (one row per device).
CREATE TABLE IF NOT EXISTS device_state (
  device_id  text PRIMARY KEY REFERENCES devices(id),
  state      boolean NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- REQUESTED commands. Kept separate from confirmed changes on purpose.
CREATE TABLE IF NOT EXISTS command_requests (
  id              bigserial PRIMARY KEY,
  device_id       text NOT NULL REFERENCES devices(id),
  requested_state boolean NOT NULL,
  source          text NOT NULL CHECK (source IN ('web', 'automation', 'api')),
  status          text NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'confirmed', 'failed', 'superseded')),
  error           text,
  requested_at    timestamptz NOT NULL DEFAULT now(),
  resolved_at     timestamptz
);
CREATE INDEX IF NOT EXISTS idx_cmd_pending ON command_requests (device_id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_cmd_time    ON command_requests (requested_at DESC);

-- CONFIRMED state changes only (this is the activity history).
CREATE TABLE IF NOT EXISTS device_events (
  id             bigserial PRIMARY KEY,
  device_id      text NOT NULL REFERENCES devices(id),
  previous_state boolean NOT NULL,
  new_state      boolean NOT NULL,
  source         text NOT NULL CHECK (source IN ('web', 'automation', 'api', 'device', 'device_reconnect')),
  command_id     bigint REFERENCES command_requests(id),
  occurred_at    timestamptz NOT NULL DEFAULT now(),
  CHECK (previous_state <> new_state)
);
CREATE INDEX IF NOT EXISTS idx_events_device_time ON device_events (device_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_time        ON device_events (occurred_at DESC);

CREATE TABLE IF NOT EXISTS connectivity_events (
  id          bigserial PRIMARY KEY,
  online      boolean NOT NULL,
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_conn_time ON connectivity_events (occurred_at DESC);

-- PLACEHOLDER: stays empty until real energy-sensor hardware + firmware exist.
CREATE TABLE IF NOT EXISTS energy_readings (
  id          bigserial PRIMARY KEY,
  recorded_at timestamptz NOT NULL,
  voltage_v   numeric(7,2),
  current_a   numeric(8,3),
  power_w     numeric(9,2),
  energy_kwh  numeric(12,4)
);
CREATE INDEX IF NOT EXISTS idx_energy_time ON energy_readings (recorded_at DESC);
