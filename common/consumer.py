import socket
import sys
import time
import traceback
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any

import pymysql
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPConnectionError, ChannelClosedByBroker

from common.config import Settings
from common.db import connect_db
from common.errors import PermanentError, TransientError
from common.events import InvalidEvent, parse_event
from common.faults import fault_after_commit, fault_before_handler
from common.idempotency import claim_event
from common.logging import log_event
from common.metrics import initialize_metrics, record_delivery, start_metrics_server
from common.rabbit import connect, declare_consumer_queue

Handler = Callable[[Any, dict[str, Any]], None]

RECONNECT_DELAY_SECONDS = 2
FATAL_CHANNEL_CODES = {404, 406}
RETRYABLE = (
    TransientError,
    pymysql.MySQLError,
    ConnectionError,
    TimeoutError,
    AMQPConnectionError,
)


@dataclass(frozen=True)
class DeliveryInfo:
    service: str
    queue: str
    worker_id: str
    delivery_tag: int
    redelivered: bool
    delivery_count: int
    event_id: str | None
    started_at: float = field(default_factory=time.monotonic)


def read_delivery_count(properties: Any) -> int:
    headers = getattr(properties, "headers", None) or {}
    try:
        return int(headers.get("x-delivery-count", 0))
    except (TypeError, ValueError):
        return 0


def _emit(info: DeliveryInfo, status: str, error: str | None, event_id: str | None = None) -> None:
    log_event(
        event_id=event_id or info.event_id,
        service=info.service,
        worker_id=info.worker_id,
        queue=info.queue,
        redelivered=info.redelivered,
        delivery_count=info.delivery_count,
        status=status,
        error=error,
    )


def _insert_received(db: Any, info: DeliveryInfo) -> int:
    with closing(db.cursor()) as cursor:
        cursor.execute(
            "INSERT INTO delivery_log (event_id, service, worker_id, queue_name, redelivered, "
            "delivery_count, status, error, received_at, processed_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'received', NULL, UTC_TIMESTAMP(3), NULL)",
            (
                info.event_id,
                info.service,
                info.worker_id,
                info.queue,
                info.redelivered,
                info.delivery_count,
            ),
        )
        log_id = int(cursor.lastrowid)
    db.commit()
    return log_id


def update_log(cursor: Any, log_id: int, status: str, error: str | None = None) -> None:
    cursor.execute(
        "UPDATE delivery_log SET status = %s, error = %s, processed_at = UTC_TIMESTAMP(3) "
        "WHERE id = %s",
        (status, error, log_id),
    )


def _finish_log(db: Any, log_id: int | None, status: str, error: str | None) -> None:
    if log_id is None:
        return
    try:
        with closing(db.cursor()) as cursor:
            update_log(cursor, log_id, status, error)
        db.commit()
    except pymysql.MySQLError as exc:
        sys.stderr.write(f"could not update delivery_log {log_id}: {exc!r}\n")


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def run_transaction(
    db: Any,
    service: str,
    log_id: int,
    handler: Handler,
    event: dict[str, Any],
) -> bool:
    try:
        with closing(db.cursor()) as cursor:
            if not claim_event(cursor, service, event["event_id"]):
                db.rollback()
                return False
            handler(cursor, event)
            update_log(cursor, log_id, "success")
        db.commit()
        return True
    except BaseException:
        db.rollback()
        raise


def _observe(info: DeliveryInfo, status: str) -> None:
    record_delivery(info.service, status, time.monotonic() - info.started_at)


def _reject(channel: BlockingChannel, info: DeliveryInfo, requeue: bool) -> None:
    channel.basic_reject(delivery_tag=info.delivery_tag, requeue=requeue)


def _fail(
    channel: BlockingChannel,
    db: Any,
    info: DeliveryInfo,
    log_id: int | None,
    status: str,
    error: str,
    event_id: str | None = None,
) -> None:
    if db is not None:
        _finish_log(db, log_id, status, error)
    _emit(info, status, error, event_id)
    _observe(info, status)
    _reject(channel, info, requeue=status == "retry")


def process_delivery(
    channel: BlockingChannel,
    settings: Settings,
    handler: Handler,
    info: DeliveryInfo,
    body: bytes,
) -> None:
    try:
        db = connect_db(settings)
    except Exception as exc:
        _fail(channel, None, info, None, "retry", _describe(exc))
        return
    with closing(db):
        try:
            log_id = _insert_received(db, info)
        except pymysql.MySQLError as exc:
            _fail(channel, None, info, None, "retry", _describe(exc))
            return
        _emit(info, "received", None)
        try:
            event = parse_event(body)
        except InvalidEvent as exc:
            _fail(channel, db, info, log_id, "rejected", str(exc))
            return
        event_id = event["event_id"]
        try:
            fault_before_handler(settings, event, info.delivery_count)
            if settings.processing_delay_ms:
                time.sleep(settings.processing_delay_ms / 1000)
            processed = run_transaction(db, info.service, log_id, handler, event)
        except InvalidEvent as exc:
            _fail(channel, db, info, log_id, "rejected", str(exc), event_id)
            return
        except PermanentError as exc:
            _fail(channel, db, info, log_id, "rejected", _describe(exc), event_id)
            return
        except RETRYABLE as exc:
            _fail(channel, db, info, log_id, "retry", _describe(exc), event_id)
            return
        except Exception as exc:
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
            _fail(channel, db, info, log_id, "retry", _describe(exc), event_id)
            return
        if not processed:
            _finish_log(db, log_id, "duplicate", None)
            _emit(info, "duplicate", None, event_id)
            _observe(info, "duplicate")
            channel.basic_ack(delivery_tag=info.delivery_tag)
            return
        _emit(info, "success", None, event_id)
        fault_after_commit(settings, event, info.redelivered)
        _observe(info, "success")
        channel.basic_ack(delivery_tag=info.delivery_tag)


def _consume(
    settings: Settings,
    service: str,
    queue: str,
    dlq: str,
    handler: Handler,
    binding_key: str | None,
) -> None:
    connection = connect(settings)
    try:
        channel = connection.channel()
        declare_consumer_queue(channel, queue, dlq, binding_key=binding_key)
        channel.basic_qos(prefetch_count=1)

        def on_message(ch: BlockingChannel, method: Any, properties: Any, body: bytes) -> None:
            info = DeliveryInfo(
                service=service,
                queue=queue,
                worker_id=settings.worker_id,
                delivery_tag=method.delivery_tag,
                redelivered=bool(method.redelivered),
                delivery_count=read_delivery_count(properties),
                event_id=getattr(properties, "message_id", None),
            )
            process_delivery(ch, settings, handler, info, body)

        channel.basic_consume(queue=queue, on_message_callback=on_message, auto_ack=False)
        channel.start_consuming()
    finally:
        if connection.is_open:
            connection.close()


def run_consumer(
    settings: Settings,
    service: str,
    queue: str,
    dlq: str,
    handler: Handler,
    binding_key: str | None = None,
) -> None:
    initialize_metrics(service)
    start_metrics_server(settings.metrics_port)
    while True:
        try:
            _consume(settings, service, queue, dlq, handler, binding_key)
            return
        except KeyboardInterrupt:
            return
        except ChannelClosedByBroker as exc:
            if exc.reply_code in FATAL_CHANNEL_CODES:
                raise
            sys.stderr.write(f"channel closed by broker, reconnecting: {exc!r}\n")
        except (AMQPConnectionError, socket.gaierror) as exc:
            sys.stderr.write(f"rabbitmq connection lost, reconnecting: {exc!r}\n")
        time.sleep(RECONNECT_DELAY_SECONDS)
