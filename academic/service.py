import json
from datetime import datetime, timezone
from uuid import uuid4

from pymysql.connections import Connection
from pymysql.cursors import DictCursor
from pymysql.err import IntegrityError

from academic.publisher import PublishError, publish
from academic.repository import (
    find_course,
    find_student,
    insert_enrollment,
    insert_outbox_event,
    insert_published_event,
    mark_failed,
    mark_published,
)
from academic.schemas import EnrollmentRequest
from common.config import Settings
from common.db import connect_db
from common.events import build_event

DUPLICATE_KEY = 1062


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class PublishFailed(Exception):
    def __init__(self, detail: str, enrollment_id: str, event_id: str) -> None:
        super().__init__(detail)
        self.enrollment_id = enrollment_id
        self.event_id = event_id


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _is_duplicate(exc: IntegrityError) -> bool:
    return bool(exc.args) and exc.args[0] == DUPLICATE_KEY


def _mark_published(connection: Connection, event_id: str, published_at: datetime) -> None:
    with connection.cursor() as cursor:
        mark_published(cursor, event_id, published_at)
    connection.commit()


def _mark_failed(connection: Connection, event_id: str, error: str) -> None:
    with connection.cursor() as cursor:
        mark_failed(cursor, event_id, error)
    connection.commit()


def enroll(settings: Settings, request: EnrollmentRequest) -> dict[str, str]:
    connection = connect_db(settings)
    try:
        with connection.cursor(DictCursor) as cursor:
            student = find_student(cursor, request.student_id)
            if student is None:
                raise NotFoundError("student not found")
            course = find_course(cursor, request.course_code)
            if course is None:
                raise NotFoundError("course not found")
        enrollment_id = "ENR-" + uuid4().hex[:12]
        event = build_event(
            {
                "enrollment_id": enrollment_id,
                "student_id": student["student_id"],
                "student_name": student["full_name"],
                "email": student["email"],
                "course_code": course["course_code"],
                "credits": int(course["credits"]),
                "semester": request.semester,
            }
        )
        created_at = _utc_now()
        payload = json.dumps(event)
        try:
            with connection.cursor() as cursor:
                insert_enrollment(
                    cursor,
                    enrollment_id,
                    request.student_id,
                    request.course_code,
                    request.semester,
                    created_at,
                )
                insert_published_event(
                    cursor,
                    event["event_id"],
                    enrollment_id,
                    settings.publish_mode,
                    payload,
                    created_at,
                )
                if settings.outbox_enabled:
                    insert_outbox_event(cursor, event["event_id"], payload, created_at)
            connection.commit()
        except IntegrityError as exc:
            connection.rollback()
            if _is_duplicate(exc):
                raise ConflictError("enrollment already exists") from exc
            raise
        result = {"enrollment_id": enrollment_id, "event_id": event["event_id"]}
        if settings.outbox_enabled:
            return result
        try:
            publish(settings, event, settings.publish_mode)
        except PublishError as exc:
            _mark_failed(connection, event["event_id"], str(exc))
            raise PublishFailed(str(exc), enrollment_id, event["event_id"]) from exc
        _mark_published(connection, event["event_id"], _utc_now())
        return result
    finally:
        connection.close()
