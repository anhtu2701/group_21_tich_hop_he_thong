import sys

from prometheus_client import Counter, Histogram, start_http_server

EVENTS_PROCESSED = Counter(
    "events_processed",
    "Deliveries finished, by service and final status",
    ["service", "status"],
)
EVENT_PROCESSING_SECONDS = Histogram(
    "event_processing_seconds",
    "Seconds from receiving a delivery to ack or reject",
    ["service"],
)


STATUSES = ("success", "duplicate", "retry", "rejected")


def initialize_metrics(service: str) -> None:
    for status in STATUSES:
        EVENTS_PROCESSED.labels(service=service, status=status)
    EVENT_PROCESSING_SECONDS.labels(service=service)


def record_delivery(service: str, status: str, elapsed_seconds: float) -> None:
    EVENTS_PROCESSED.labels(service=service, status=status).inc()
    EVENT_PROCESSING_SECONDS.labels(service=service).observe(elapsed_seconds)


def start_metrics_server(port: int) -> None:
    try:
        start_http_server(port)
    except OSError as exc:
        sys.stderr.write(f"cannot start metrics server on port {port}: {exc!r}\n")
        raise
