from datetime import datetime
from typing import Any

from pymysql.cursors import Cursor, DictCursor


def find_student(cursor: Cursor, student_id: str) -> dict[str, Any] | None:
    cursor.execute(
        "SELECT student_id, full_name, email FROM students WHERE student_id = %s",
        (student_id,),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return {
        "student_id": row["student_id"],
        "full_name": row["full_name"],
        "email": row["email"],
    }


def find_course(cursor: Cursor, course_code: str) -> dict[str, Any] | None:
    cursor.execute(
        "SELECT course_code, course_name, credits FROM courses WHERE course_code = %s",
        (course_code,),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return {
        "course_code": row["course_code"],
        "course_name": row["course_name"],
        "credits": row["credits"],
    }


def insert_enrollment(
    cursor: Cursor,
    enrollment_id: str,
    student_id: str,
    course_code: str,
    semester: str,
    created_at: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO enrollments (enrollment_id, student_id, course_code, semester, created_at)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (enrollment_id, student_id, course_code, semester, created_at),
    )


def insert_published_event(
    cursor: Cursor,
    event_id: str,
    enrollment_id: str,
    mode: str,
    payload: str,
    created_at: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO published_events (
            event_id, enrollment_id, mode, payload, status, error, created_at, published_at
        )
        VALUES (%s, %s, %s, %s, 'pending', NULL, %s, NULL)
        """,
        (event_id, enrollment_id, mode, payload, created_at),
    )


def mark_published(cursor: Cursor, event_id: str, published_at: datetime) -> None:
    cursor.execute(
        """
        UPDATE published_events
        SET status = 'published', published_at = %s, error = NULL
        WHERE event_id = %s
        """,
        (published_at, event_id),
    )


def mark_failed(cursor: Cursor, event_id: str, error: str) -> None:
    cursor.execute(
        """
        UPDATE published_events
        SET status = 'failed', error = %s
        WHERE event_id = %s
        """,
        (error, event_id),
    )


def insert_outbox_event(cursor: Cursor, event_id: str, payload: str, created_at: datetime) -> None:
    cursor.execute(
        "INSERT INTO outbox (event_id, payload, created_at) VALUES (%s, %s, %s)",
        (event_id, payload, created_at),
    )


def pending_outbox_events(cursor: DictCursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT o.event_id, o.payload, p.mode
        FROM outbox AS o
        JOIN published_events AS p ON p.event_id = o.event_id
        WHERE o.sent_at IS NULL
        ORDER BY o.id LIMIT 50
        """
    )
    return list(cursor.fetchall())


def mark_outbox_sent(cursor: Cursor, event_id: str, sent_at: datetime) -> None:
    cursor.execute(
        "UPDATE outbox SET sent_at = %s, last_error = NULL WHERE event_id = %s",
        (sent_at, event_id),
    )
    mark_published(cursor, event_id, sent_at)


def record_outbox_error(cursor: Cursor, event_id: str, error: str) -> None:
    cursor.execute(
        "UPDATE outbox SET last_error = %s WHERE event_id = %s AND sent_at IS NULL",
        (error, event_id),
    )
