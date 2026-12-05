import socket
import sys
import time

import pika
from pika.adapters.blocking_connection import BlockingChannel, BlockingConnection
from pika.exceptions import AMQPConnectionError

from common.config import Settings

EVENTS_EXCHANGE = "academic.events"
DLX = "academic.dlx"
DELIVERY_LIMIT = 3
RETRY_MIN_MS = 2000
RETRY_MAX_MS = 10000
RETRY_INTERVAL_SECONDS = 2
HEARTBEAT_SECONDS = 60


def connect(settings: Settings, attempts: int = 30) -> BlockingConnection:
    parameters = pika.ConnectionParameters(
        host=settings.rabbitmq_host,
        port=settings.rabbitmq_port,
        credentials=pika.PlainCredentials(settings.rabbitmq_user, settings.rabbitmq_password),
        heartbeat=HEARTBEAT_SECONDS,
        blocked_connection_timeout=300,
    )
    for attempt in range(1, attempts + 1):
        try:
            return pika.BlockingConnection(parameters)
        except (AMQPConnectionError, socket.gaierror) as exc:
            if attempt == attempts:
                raise
            sys.stderr.write(f"rabbitmq not ready (attempt {attempt}/{attempts}): {exc!r}\n")
            time.sleep(RETRY_INTERVAL_SECONDS)
    raise AssertionError("attempts must be at least 1")


def declare_events_exchange(channel: BlockingChannel) -> None:
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True)


def queue_arguments(queue: str) -> dict[str, str | int]:
    return {
        "x-queue-type": "quorum",
        "x-delivery-limit": DELIVERY_LIMIT,
        "x-dead-letter-exchange": DLX,
        "x-dead-letter-routing-key": queue,
        "x-delayed-retry-type": "failed",
        "x-delayed-retry-min": RETRY_MIN_MS,
        "x-delayed-retry-max": RETRY_MAX_MS,
    }


def declare_consumer_queue(
    channel: BlockingChannel,
    queue: str,
    dlq: str,
    binding_key: str | None = None,
) -> None:
    channel.exchange_declare(exchange=DLX, exchange_type="direct", durable=True)
    channel.queue_declare(queue=dlq, durable=True, arguments={"x-queue-type": "quorum"})
    channel.queue_bind(queue=dlq, exchange=DLX, routing_key=queue)
    channel.queue_declare(queue=queue, durable=True, arguments=queue_arguments(queue))
    if binding_key:
        declare_events_exchange(channel)
        channel.queue_bind(queue=queue, exchange=EVENTS_EXCHANGE, routing_key=binding_key)
