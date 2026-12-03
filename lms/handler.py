from typing import Any


def handle_enrolled(cursor: Any, event: dict[str, Any]) -> None:
    data = event["data"]
    cursor.execute(
        "INSERT INTO class_members (student_id, course_code, semester, joined_at) "
        "VALUES (%s, %s, %s, UTC_TIMESTAMP(3)) "
        "ON DUPLICATE KEY UPDATE joined_at = joined_at",
        (data["student_id"], data["course_code"], data["semester"]),
    )
