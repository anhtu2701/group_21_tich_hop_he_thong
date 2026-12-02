from collections.abc import Callable
from email.message import EmailMessage
import smtplib
from typing import Any

from common.errors import TransientError
from notification.mailer import build_enrollment_email, send_email

Handler = Callable[[Any, dict[str, Any]], None]
MailSender = Callable[[EmailMessage], None]


def build_handler(
    smtp_host: str,
    smtp_port: int,
    sender: MailSender | None = None,
) -> Handler:
    deliver: MailSender = sender or (
        lambda message: send_email(message, smtp_host, smtp_port)
    )

    def handle_enrolled(cursor: Any, event: dict[str, Any]) -> None:
        message = build_enrollment_email(event)
        try:
            deliver(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise TransientError(f"smtp delivery failed: {exc}") from exc
        cursor.execute(
            "INSERT INTO sent_notifications (event_id, recipient, subject, sent_at) "
            "VALUES (%s, %s, %s, UTC_TIMESTAMP(3))",
            (
                event["event_id"],
                event["data"]["email"],
                str(message["Subject"]),
            ),
        )

    return handle_enrolled
