import argparse
import os
import sys
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymysql
from pika.adapters.blocking_connection import BlockingConnection
from pika.exceptions import AMQPError, ChannelClosedByBroker
from pymysql.connections import Connection

from common.config import load_settings
from common.errors import ConfigError
from common.rabbit import connect
from scripts.verify import load_dotenv_file

KNOWN_QUEUES = (
    "s1.finance.work",
    "s1.finance.work.dlq",
    "finance.enrolled.q",
    "finance.enrolled.dlq",
    "notification.enrolled.q",
    "notification.enrolled.dlq",
    "analytics.enrolled.q",
    "analytics.enrolled.dlq",
    "lms.enrolled.q",
    "lms.enrolled.dlq",
)

TABLES_TO_CLEAR = (
    ("academic_db", "published_events"),
    ("academic_db", "enrollments"),
    ("finance_db", "tuition_charges"),
    ("finance_db", "processed_events"),
    ("finance_db", "delivery_log"),
    ("notification_db", "sent_notifications"),
    ("notification_db", "processed_events"),
    ("notification_db", "delivery_log"),
    ("analytics_db", "course_stats"),
    ("analytics_db", "processed_events"),
    ("analytics_db", "delivery_log"),
    ("lms_db", "class_members"),
    ("lms_db", "processed_events"),
    ("lms_db", "delivery_log"),
)


def resolve_reset_env(env: Mapping[str, str] | None = None, dotenv_path: Path | None = None) -> dict[str, str]:
    merged: dict[str, str] = {}
    if env is None:
        merged.update(load_dotenv_file(dotenv_path or (ROOT / ".env")))
        merged.update(os.environ)
    else:
        merged.update(env)
    if not merged.get("RABBITMQ_HOST"):
        merged["RABBITMQ_HOST"] = "localhost"
    if not merged.get("DB_HOST"):
        merged["DB_HOST"] = "localhost"
    if not merged.get("DB_PORT"):
        merged["DB_PORT"] = "3307"
    return merged


def connect_root_db(env: Mapping[str, str]) -> Connection:
    password = env.get("MYSQL_ROOT_PASSWORD", "")
    if not password:
        raise ConfigError("missing required environment variable MYSQL_ROOT_PASSWORD")
    try:
        port = int(env.get("DB_PORT", "3307"))
    except ValueError as exc:
        raise ConfigError(f"DB_PORT must be an integer, got {env.get('DB_PORT')!r}") from exc
    return pymysql.connect(
        host=env.get("DB_HOST", "localhost"),
        port=port,
        user="root",
        password=password,
        charset="utf8mb4",
        autocommit=False,
    )


def table_exists(cursor: pymysql.cursors.Cursor, schema: str, table: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.tables "
        "WHERE table_schema = %s AND table_name = %s",
        (schema, table),
    )
    row = cursor.fetchone()
    return bool(row and row[0] > 0)


def clear_databases(connection: Connection) -> list[str]:
    cleared: list[str] = []
    try:
        with closing(connection.cursor()) as cursor:
            if table_exists(cursor, "academic_db", "outbox"):
                cursor.execute("DELETE FROM academic_db.outbox")
                cleared.append("academic_db.outbox")
            for schema, table in TABLES_TO_CLEAR:
                cursor.execute(f"DELETE FROM {schema}.{table}")
                cleared.append(f"{schema}.{table}")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    return cleared


def purge_existing_queues(connection: BlockingConnection) -> list[str]:
    purged: list[str] = []
    for queue_name in KNOWN_QUEUES:
        channel = connection.channel()
        try:
            channel.queue_declare(queue=queue_name, passive=True)
            channel.queue_purge(queue=queue_name)
            purged.append(queue_name)
        except ChannelClosedByBroker as exc:
            if exc.reply_code != 404:
                raise
        finally:
            if channel.is_open:
                channel.close()
    return purged


def run_reset(env: Mapping[str, str]) -> tuple[list[str], list[str]]:
    settings = load_settings(env)
    with closing(connect_root_db(env)) as db_conn:
        cleared = clear_databases(db_conn)
    rabbit_conn = connect(settings)
    try:
        purged = purge_existing_queues(rabbit_conn)
    finally:
        if rabbit_conn.is_open:
            rabbit_conn.close()
    return cleared, purged


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="reset")
    parser.add_argument("--yes", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = parse_args(argv)
    if not args.yes:
        sys.stderr.write("reset requires --yes\n")
        return 2

    try:
        cleared, purged = run_reset(resolve_reset_env(env))
    except (ConfigError, pymysql.MySQLError, AMQPError, OSError) as exc:
        sys.stderr.write(f"reset failed: {type(exc).__name__}: {exc}\n")
        return 1

    purged_text = ", ".join(purged) if purged else "none"
    sys.stdout.write(f"cleared_tables={len(cleared)} purged_queues={purged_text}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
