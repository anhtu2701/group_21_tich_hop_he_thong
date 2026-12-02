import os
from typing import Any

from common.config import Settings


def fault_after_commit(settings: Settings, event: dict[str, Any], redelivered: bool) -> None:
    if settings.fault_mode != "crash_after_commit" or redelivered:
        return
    if event["data"]["course_code"] != settings.fault_course_code:
        return
    # Exit before ack on purpose so the broker redelivers a message that is already committed.
    os._exit(1)
