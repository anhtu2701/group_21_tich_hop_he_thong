from common.config import load_settings
from common.consumer import run_consumer
from notification.handler import build_handler

SERVICE_NAME = "notification"
QUEUE_NAME = "notification.enrolled.q"
DLQ_NAME = "notification.enrolled.dlq"
BINDING_KEY = "student.enrolled"


def main() -> None:
    settings = load_settings()
    run_consumer(
        settings,
        SERVICE_NAME,
        QUEUE_NAME,
        DLQ_NAME,
        build_handler(settings.smtp_host, settings.smtp_port),
        BINDING_KEY,
    )


if __name__ == "__main__":
    main()
