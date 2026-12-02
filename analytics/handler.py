from typing import Any


def handle_enrolled(cursor: Any, event: dict[str, Any]) -> None:
    data = event["data"]
    cursor.execute(
        "INSERT INTO course_stats (course_code, semester, enrollment_count) "
        "VALUES (%s, %s, 1) "
        "ON DUPLICATE KEY UPDATE enrollment_count = enrollment_count + 1",
        (data["course_code"], data["semester"]),
    )

