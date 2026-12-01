import pymysql


def claim_event(cursor, consumer_name: str, event_id: str) -> bool:
    try:
        cursor.execute(
            "INSERT INTO processed_events (consumer_name, event_id, processed_at) "
            "VALUES (%s, %s, UTC_TIMESTAMP(3))",
            (consumer_name, event_id),
        )
    except pymysql.err.IntegrityError as exc:
        if exc.args and exc.args[0] == 1062:
            return False
        raise
    return True
