-- Automation (schedules + timers) and notifications.

CREATE TABLE IF NOT EXISTS schedules (
  id              bigserial PRIMARY KEY,
  device_id       text NOT NULL REFERENCES devices(id),
  requested_state boolean NOT NULL,
  kind            text NOT NULL CHECK (kind IN ('daily', 'once')),   -- 'once' also covers "timer in N minutes"
  time_of_day     time,                                              -- daily: local time in the server TIMEZONE
  days            smallint NOT NULL DEFAULT 127 CHECK (days BETWEEN 1 AND 127),  -- bit0 = Monday ... bit6 = Sunday
  run_at          timestamptz,                                       -- once
  enabled         boolean NOT NULL DEFAULT true,
  last_fired_at   timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  CHECK ((kind = 'daily' AND time_of_day IS NOT NULL) OR (kind = 'once' AND run_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_schedules_enabled ON schedules (enabled);

CREATE TABLE IF NOT EXISTS notifications (
  id         bigserial PRIMARY KEY,
  kind       text NOT NULL,
  title      text NOT NULL,
  body       text NOT NULL DEFAULT '',
  read       boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_notif_time ON notifications (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notif_unread ON notifications (id) WHERE NOT read;
