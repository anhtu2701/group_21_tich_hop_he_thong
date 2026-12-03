import json
import threading
import time
from contextlib import closing
from datetime import datetime, timezone

from pymysql import MySQLError
from pymysql.cursors import DictCursor

from academic.publisher import PublishError, publish
from academic.repository import mark_outbox_sent, pending_outbox_events, record_outbox_error
from common.config import Settings, load_settings
from common.db import connect_db
from common.logging import log_event

POLL_INTERVAL_SECONDS = 1


def relay_batch(settings: Settings) -> None:
    with closing(connect_db(settings)) as connection:
        with connection.cursor(DictCursor) as cursor:
            events = pending_outbox_events(cursor)
        for row in events:
            event_id = row["event_id"]
            try:
                publish(settings, json.loads(row["payload"]), row["mode"])
            except PublishError as exc:
                with connection.cursor() as cursor:
                    record_outbox_error(cursor, event_id, str(exc))
                connection.commit()
                log_event(service="academic-relay", event_id=event_id, status="retry", error=str(exc))
                continue
            with connection.cursor() as cursor:
                mark_outbox_sent(cursor, event_id, datetime.now(timezone.utc).replace(tzinfo=None))
            connection.commit()
            log_event(service="academic-relay", event_id=event_id, status="published")


def wait_forever() -> None:
    threading.Event().wait()


def main() -> None:
    settings = load_settings()
    if not settings.outbox_enabled:
        wait_forever()
        return
    while True:
        try:
            relay_batch(settings)
        except MySQLError as exc:
            log_event(service="academic-relay", status="retry", error=str(exc))
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
