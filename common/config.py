import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass

from common.errors import ConfigError

MODES = ("work_queue", "pubsub")
FAULT_MODES = ("none", "crash_after_commit", "fail_times", "fail_always")


@dataclass(frozen=True)
class Settings:
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_user: str
    rabbitmq_password: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    worker_id: str
    publish_mode: str
    consume_mode: str
    processing_delay_ms: int
    tuition_per_credit: int
    smtp_host: str
    smtp_port: int
    metrics_port: int
    fault_mode: str
    fault_course_code: str
    fault_fail_times: int
    outbox_enabled: bool = False


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "")
    if not value:
        raise ConfigError(f"missing required environment variable {name}")
    return value


def _integer(env: Mapping[str, str], name: str, default: int, minimum: int = 0) -> int:
    raw = env.get(name, "")
    if raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}, got {value}")
    return value


def _choice(env: Mapping[str, str], name: str, default: str, allowed: tuple[str, ...]) -> str:
    value = env.get(name, "") or default
    if value not in allowed:
        raise ConfigError(f"{name} must be one of {', '.join(allowed)}, got {value!r}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    mode = source.get("MODE", "") or "pubsub"
    return Settings(
        rabbitmq_host=source.get("RABBITMQ_HOST", "") or "rabbitmq",
        rabbitmq_port=_integer(source, "RABBITMQ_PORT", 5672, 1),
        rabbitmq_user=_required(source, "RABBITMQ_USER"),
        rabbitmq_password=_required(source, "RABBITMQ_PASSWORD"),
        db_host=source.get("DB_HOST", "") or "mysql",
        db_port=_integer(source, "DB_PORT", 3306, 1),
        db_name=source.get("DB_NAME", ""),
        db_user=source.get("DB_USER", ""),
        db_password=source.get("DB_PASSWORD", ""),
        worker_id=source.get("WORKER_ID", "") or socket.gethostname(),
        publish_mode=_choice(source, "PUBLISH_MODE", mode, MODES),
        consume_mode=_choice(source, "CONSUME_MODE", mode, MODES),
        processing_delay_ms=_integer(source, "PROCESSING_DELAY_MS", 0),
        tuition_per_credit=_integer(source, "TUITION_PER_CREDIT", 500000, 1),
        smtp_host=source.get("SMTP_HOST", "") or "mailpit",
        smtp_port=_integer(source, "SMTP_PORT", 1025, 1),
        metrics_port=_integer(source, "METRICS_PORT", 9100, 1),
        fault_mode=_choice(source, "FAULT_MODE", "none", FAULT_MODES),
        fault_course_code=source.get("FAULT_COURSE_CODE", ""),
        fault_fail_times=_integer(source, "FAULT_FAIL_TIMES", 2),
        outbox_enabled=_choice(source, "OUTBOX_ENABLED", "false", ("false", "true")) == "true",
    )
