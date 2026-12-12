-- Aeron software upgrade: multi-user roles. No environmental sensor tables.
CREATE TABLE IF NOT EXISTS app_users (
  id bigserial PRIMARY KEY,
  username text UNIQUE NOT NULL,
  password_hash text NOT NULL,
  role text NOT NULL CHECK (role IN ('admin','teacher','viewer')),
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
