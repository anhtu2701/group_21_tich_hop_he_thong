import json
import sys
from datetime import datetime, timezone
from typing import Any

FIELDS = (
    "event_id",
    "service",
    "worker_id",
    "queue",
    "redelivered",
    "delivery_count",
    "status",
    "error",
)


def utc_timestamp() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def log_event(**fields: Any) -> None:
    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise ValueError(f"unknown log fields: {', '.join(sorted(unknown))}")
    record = {"ts": utc_timestamp()}
    record.update({name: fields.get(name) for name in FIELDS})
    sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    sys.stdout.flush()
