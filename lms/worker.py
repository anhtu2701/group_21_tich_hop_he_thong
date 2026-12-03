from common.config import load_settings
from common.consumer import run_consumer
from lms.handler import handle_enrolled

SERVICE_NAME = "lms"
QUEUE_NAME = "lms.enrolled.q"
DLQ_NAME = "lms.enrolled.dlq"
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
