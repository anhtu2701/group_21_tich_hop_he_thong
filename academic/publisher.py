import json
from contextlib import closing
from typing import Any

import pika
from pika.exceptions import AMQPError, NackError, UnroutableError

from common.config import Settings
from common.errors import ConfigError
from common.events import EVENT_TYPE
from common.rabbit import connect, declare_events_exchange


class PublishError(Exception):
    pass


def route_for(mode: str) -> tuple[str, str]:
    if mode == "work_queue":
        return "", "s1.finance.work"
    if mode == "pubsub":
        return "academic.events", "student.enrolled"
    raise ConfigError(f"unknown publish mode {mode!r}")


def message_properties(event: dict[str, Any]) -> pika.BasicProperties:
    return pika.BasicProperties(
        content_type="application/json",
        delivery_mode=2,
        message_id=event["event_id"],
        type=EVENT_TYPE,
    )


def publish(settings: Settings, event: dict[str, Any], mode: str) -> None:
    exchange, routing_key = route_for(mode)
    try:
        with closing(connect(settings, attempts=2)) as connection:
            channel = connection.channel()
            if exchange:
                declare_events_exchange(channel)
            channel.confirm_delivery()
            channel.basic_publish(
                exchange=exchange,
                routing_key=routing_key,
                body=json.dumps(event).encode(),
                properties=message_properties(event),
                mandatory=True,
            )
    except (UnroutableError, NackError, AMQPError, OSError) as exc:
        raise PublishError(f"publish failed: {exc}") from exc
