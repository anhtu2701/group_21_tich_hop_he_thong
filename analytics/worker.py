from analytics.handler import handle_enrolled
from common.config import load_settings
from common.consumer import run_consumer

SERVICE_NAME = "analytics"
QUEUE_NAME = "analytics.enrolled.q"
DLQ_NAME = "analytics.enrolled.dlq"
BINDING_KEY = "student.enrolled"


def main() -> None:
    settings = load_settings()
    run_consumer(
        settings,
        SERVICE_NAME,
        QUEUE_NAME,
        DLQ_NAME,
        handle_enrolled,
        BINDING_KEY,
    )


if __name__ == "__main__":
    main()

