import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import NackError, UnroutableError

from common.config import load_settings
from common.rabbit import connect
from scripts.verify import resolve_host_env


def _headers(properties: Any) -> dict[str, Any]:
    return dict(getattr(properties, "headers", None) or {})


def _is_broker_header(name: str) -> bool:
    return (
        name in ("x-death", "x-delivery-count")
        or name.startswith("x-first-death-")
        or name.startswith("x-last-death-")
    )


def properties_for_replay(properties: Any) -> pika.BasicProperties:
    headers = {key: value for key, value in _headers(properties).items() if not _is_broker_header(key)}
    return pika.BasicProperties(
        content_type=getattr(properties, "content_type", None) or "application/json",
        delivery_mode=getattr(properties, "delivery_mode", None) or 2,
        message_id=getattr(properties, "message_id", None),
        type=getattr(properties, "type", None),
        headers=headers or None,
    )


def write_message(properties: Any, body: bytes) -> None:
    headers = _headers(properties)
    text = body.decode("utf-8", errors="replace")
    sys.stdout.write(f"message_id={getattr(properties, 'message_id', None)}\n")
    sys.stdout.write("x-death=" + json.dumps(headers.get("x-death"), ensure_ascii=False, default=str) + "\n")
    sys.stdout.write(f"body={text}\n")


def list_messages(channel: BlockingChannel, dlq: str) -> int:
    last_tag: int | None = None
    count = 0
    while True:
        method, properties, body = channel.basic_get(queue=dlq, auto_ack=False)
        if method is None:
            break
        write_message(properties, body)
        last_tag = method.delivery_tag
        count += 1
    if last_tag is not None:
        # Intentional basic_nack: from RabbitMQ 4.3 it keeps the quorum delivery-count, unlike reject or closing the channel.
        channel.basic_nack(delivery_tag=last_tag, multiple=True, requeue=True)
    return count


def replay_messages(channel: BlockingChannel, dlq: str, queue: str, limit: int) -> int:
    channel.confirm_delivery()
    replayed = 0
    while replayed < limit:
        method, properties, body = channel.basic_get(queue=dlq, auto_ack=False)
        if method is None:
            break
        channel.basic_publish(
            exchange="",
            routing_key=queue,
            body=body,
            properties=properties_for_replay(properties),
            mandatory=True,
        )
        channel.basic_ack(delivery_tag=method.delivery_tag)
        replayed += 1
    return replayed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dlq")
    commands = parser.add_subparsers(dest="command", required=True)

    list_cmd = commands.add_parser("list")
    list_cmd.add_argument("--dlq", required=True)

    replay_cmd = commands.add_parser("replay")
    replay_cmd.add_argument("--dlq", required=True)
    replay_cmd.add_argument("--queue", required=True)
    replay_cmd.add_argument("--limit", type=int, required=True)

    purge_cmd = commands.add_parser("purge")
    purge_cmd.add_argument("--dlq", required=True)
    purge_cmd.add_argument("--yes", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "purge" and not args.yes:
        sys.stderr.write("purge requires --yes\n")
        return 2
    connection = connect(load_settings(resolve_host_env()))
    try:
        channel = connection.channel()
        if args.command == "list":
            list_messages(channel, args.dlq)
        elif args.command == "replay":
            try:
                replayed = replay_messages(channel, args.dlq, args.queue, args.limit)
            except (UnroutableError, NackError) as exc:
                sys.stderr.write(f"replay failed, message stays in {args.dlq}: {exc!r}\n")
                return 1
            sys.stdout.write(f"replayed={replayed}\n")
        else:
            channel.queue_purge(queue=args.dlq)
            sys.stdout.write(f"purged {args.dlq}\n")
    finally:
        if connection.is_open:
            connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
