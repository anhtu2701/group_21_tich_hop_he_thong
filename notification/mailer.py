from email.message import EmailMessage
import smtplib
from typing import Any

SENDER_ADDRESS = "noreply@example.test"
SMTP_TIMEOUT_SECONDS = 10.0


def build_subject(course_code: str) -> str:
    return f"Xác nhận đăng ký học phần {course_code}"


def build_enrollment_email(event: dict[str, Any]) -> EmailMessage:
    data = event["data"]
    message = EmailMessage()
    message["From"] = SENDER_ADDRESS
    message["To"] = data["email"]
    message["Subject"] = build_subject(data["course_code"])
    message.set_content(
        f"Xin chào {data['student_name']},\n\n"
        f"Hệ thống xác nhận đăng ký học phần của bạn:\n"
        f"- Mã sinh viên: {data['student_id']}\n"
        f"- Họ tên: {data['student_name']}\n"
        f"- Mã học phần: {data['course_code']}\n"
        f"- Số tín chỉ: {data['credits']}\n"
        f"- Học kỳ: {data['semester']}\n"
        f"- Mã sự kiện: {event['event_id']}\n"
    )
    return message


def send_email(
    message: EmailMessage,
    smtp_host: str,
    smtp_port: int,
    timeout: float = SMTP_TIMEOUT_SECONDS,
) -> None:
    with smtplib.SMTP(host=smtp_host, port=smtp_port, timeout=timeout) as client:
        client.send_message(message)
