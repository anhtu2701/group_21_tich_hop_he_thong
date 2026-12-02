from typing import Any

from common.consumer import Handler

UNPAID = "UNPAID"


def calculate_amount(credits: int, unit_price: int) -> int:
    return credits * unit_price


def build_handler(unit_price: int) -> Handler:
    def handle_enrolled(cursor: Any, event: dict[str, Any]) -> None:
        data = event["data"]
        cursor.execute(
            "INSERT INTO tuition_charges (event_id, enrollment_id, student_id, course_code, "
            "semester, credits, unit_price, amount, status, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, UTC_TIMESTAMP(3))",
            (
                event["event_id"],
                data["enrollment_id"],
                data["student_id"],
                data["course_code"],
                data["semester"],
                data["credits"],
                unit_price,
                calculate_amount(data["credits"], unit_price),
                UNPAID,
            ),
        )

    return handle_enrolled
