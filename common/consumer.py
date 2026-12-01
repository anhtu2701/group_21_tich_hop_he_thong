import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from common.faults import fault_after_commit
from common.idempotency import claim_event


def _log_status(
    event_id: str,
    service: str,
    worker_id: str,
    queue: str,
    redelivered: bool,
    delivery_count: int,
    status: str,
    error: str | None,
) -> None:
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    print(
        json.dumps(
            {
                "ts": timestamp,
                "event_id": event_id,
                "service": service,
                "worker_id": worker_id,
                "queue": queue,
                "redelivered": redelivered,
                "delivery_count": delivery_count,
                "status": status,
                "error": error,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


def _insert_received(
    cursor,
    event: dict,
    settings,
    service: str,
    queue: str,
    redelivered: bool,
    delivery_count: int,
) -> int:
    cursor.execute(
        "INSERT INTO delivery_log ("
        "event_id, service, worker_id, queue_name, redelivered, delivery_count, "
        "status, error, received_at, processed_at"
        ") VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, UTC_TIMESTAMP(3), NULL)",
        (
            event["event_id"],
            service,
            settings.worker_id,
            queue,
            redelivered,
            delivery_count,
            "received",
        ),
    )
    return int(cursor.lastrowid)


def _mark_delivery(cursor, log_id: int, status: str) -> None:
    cursor.execute(
        "UPDATE delivery_log SET status = %s, processed_at = UTC_TIMESTAMP(3) WHERE id = %s",
        (status, log_id),
    )


def process_delivery(
    db,
    channel,
    delivery_tag: int,
    event: dict,
    settings,
    service: str,
    queue: str,
    handler: Callable[[Any, dict], None],
    redelivered: bool,
    delivery_count: int,
) -> None:
    cursor = db.cursor()
    try:
        log_id = _insert_received(
            cursor,
            event,
            settings,
            service,
            queue,
            redelivered,
            delivery_count,
        )
        db.commit()
        db.begin()
        try:
            if not claim_event(cursor, service, event["event_id"]):
                db.rollback()
                _mark_delivery(cursor, log_id, "duplicate")
                db.commit()
                _log_status(
                    event["event_id"],
                    service,
                    settings.worker_id,
                    queue,
                    redelivered,
                    delivery_count,
                    "duplicate",
                    None,
                )
                channel.basic_ack(delivery_tag=delivery_tag)
                return
            handler(cursor, event)
            _mark_delivery(cursor, log_id, "success")
            db.commit()
        except Exception as exc:
            db.rollback()
            _log_status(
                event["event_id"],
                service,
                settings.worker_id,
                queue,
                redelivered,
                delivery_count,
                "retry",
                str(exc),
            )
            raise
        _log_status(
            event["event_id"],
            service,
            settings.worker_id,
            queue,
            redelivered,
            delivery_count,
            "success",
            None,
        )
        fault_after_commit(settings, event, redelivered)
        channel.basic_ack(delivery_tag=delivery_tag)
    finally:
        cursor.close()


def run_consumer(
    settings,
    service: str,
    queue: str,
    dlq: str,
    handler: Callable[[Any, dict], None],
    binding_key: str | None = None,
) -> None:
    from common.db import connect_db
    from common.events import parse_event
    from common.rabbit import connect, declare_consumer_queue

    db = connect_db(settings)
    rabbit = connect(settings)
    channel = rabbit.channel()
    channel.basic_qos(prefetch_count=1)
    declare_consumer_queue(channel, queue, dlq, binding_key=binding_key)

    def on_message(ch, method, _properties, body: bytes) -> None:
        process_delivery(
            db,
            ch,
            method.delivery_tag,
            parse_event(body),
            settings,
            service,
            queue,
            handler,
            bool(method.redelivered),
            int(getattr(method, "delivery_count", 0) or 0),
        )

    channel.basic_consume(queue=queue, on_message_callback=on_message, auto_ack=False)
    channel.start_consuming()
