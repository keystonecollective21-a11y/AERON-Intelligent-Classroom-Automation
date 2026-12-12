import os
import uuid
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _req(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    database_url: str
    mqtt_host: str
    mqtt_port: int
    mqtt_tls: bool
    mqtt_username: str
    mqtt_password: str
    mqtt_client_id: str
    topic_prefix: str
    admin_password: str
    jwt_secret: str
    token_ttl_min: int
    cors_origins: list
    confirm_timeout_s: float
    enable_mqtt: bool
    timezone: str
    ntfy_topic: str
    ntfy_server: str
    power_alert_w: float


def load_settings() -> Settings:
    secret = _req("JWT_SECRET")
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 characters")
    tz = os.getenv("TIMEZONE", "Asia/Kolkata")
    try:
        ZoneInfo(tz)
    except Exception:
        raise RuntimeError(f"TIMEZONE {tz!r} is not a valid IANA time zone, e.g. Asia/Kolkata") from None
    return Settings(
        database_url=_req("DATABASE_URL"),
        mqtt_host=_req("MQTT_HOST"),
        mqtt_port=int(os.getenv("MQTT_PORT", "8883")),
        mqtt_tls=_bool("MQTT_TLS", "true"),
        mqtt_username=os.getenv("MQTT_USERNAME", ""),
        mqtt_password=os.getenv("MQTT_PASSWORD", ""),
        mqtt_client_id=os.getenv("MQTT_CLIENT_ID", f"aeron-backend-{uuid.uuid4().hex[:6]}"),
        topic_prefix=os.getenv("MQTT_TOPIC_PREFIX", "classroom").strip("/"),
        admin_password=_req("ADMIN_PASSWORD"),
        jwt_secret=secret,
        token_ttl_min=int(os.getenv("TOKEN_TTL_MIN", "720")),
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()],
        confirm_timeout_s=float(os.getenv("CONFIRM_TIMEOUT_S", "10")),
        enable_mqtt=_bool("ENABLE_MQTT", "true"),
        timezone=tz,
        ntfy_topic=os.getenv("NTFY_TOPIC", "").strip(),
        ntfy_server=os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/"),
        power_alert_w=float(os.getenv("POWER_ALERT_W", "0")),
    )


settings = load_settings()
