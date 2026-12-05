import argparse
import json
import sys
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError, NackError, UnroutableError

from common.config import Settings, load_settings
from common.errors import ConfigError
from common.rabbit import EVENTS_EXCHANGE, connect, declare_events_exchange
from scripts.verify import resolve_host_env


def build_raw_properties(raw_body: bytes) -> pika.BasicProperties:
    message_id: str | None = None
    event_type: str | None = None
    try:
        parsed = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        parsed = None
    if isinstance(parsed, Mapping):
        raw_id = parsed.get("event_id")
        if isinstance(raw_id, str) and raw_id:
            message_id = raw_id
        raw_type = parsed.get("event_type")
        if isinstance(raw_type, str) and raw_type:
            event_type = raw_type
    return pika.BasicProperties(
        content_type="application/json",
        delivery_mode=2,
        message_id=message_id,
        type=event_type,
    )


def publish_raw_bytes(
    channel: BlockingChannel,
    exchange: str,
    routing_key: str,
    raw_body: bytes,
) -> pika.BasicProperties:
    if exchange == EVENTS_EXCHANGE:
        declare_events_exchange(channel)
    properties = build_raw_properties(raw_body)
    channel.confirm_delivery()
    channel.basic_publish(
        exchange=exchange,
        routing_key=routing_key,
        body=raw_body,
        properties=properties,
        mandatory=True,
    )
    return properties


def run_publish(settings: Settings, exchange: str, routing_key: str, raw_body: bytes) -> pika.BasicProperties:
    with closing(connect(settings, attempts=2)) as connection:
        channel = connection.channel()
        return publish_raw_bytes(channel, exchange, routing_key, raw_body)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="publish_raw")
    parser.add_argument("--exchange", nargs="?", const="", default="")
    parser.add_argument("--routing-key", required=True)
    parser.add_argument("--file", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = parse_args(argv)
    file_path = Path(args.file)
    if not file_path.is_file():
        sys.stderr.write(f"file not found: {file_path}\n")
        return 1
    raw_body = file_path.read_bytes()

    resolved_env = resolve_host_env(env)
    try:
        settings = load_settings(resolved_env)
        properties = run_publish(settings, args.exchange, args.routing_key, raw_body)
    except UnroutableError as exc:
        sys.stderr.write(
            f"unroutable message for exchange={args.exchange!r} routing_key={args.routing_key!r}: {exc!r}\n"
        )
        return 2
    except (ConfigError, NackError, AMQPError, OSError) as exc:
        sys.stderr.write(f"publish failed: {type(exc).__name__}: {exc}\n")
        return 1

    sys.stdout.write(
        f"published exchange={args.exchange!r} routing_key={args.routing_key!r} "
        f"bytes={len(raw_body)} message_id={properties.message_id}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
