from datetime import datetime
from typing import Any

from pymysql.cursors import Cursor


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
