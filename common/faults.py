import os
from typing import Any

from common.config import Settings
from common.errors import TransientError


def fault_before_handler(settings: Settings, event: dict[str, Any], delivery_count: int) -> None:
    if event["data"]["course_code"] != settings.fault_course_code:
        return
    if settings.fault_mode == "fail_always" or (
        settings.fault_mode == "fail_times" and delivery_count < settings.fault_fail_times
    ):
        raise TransientError(f"injected {settings.fault_mode} at delivery_count {delivery_count}")


def fault_after_commit(settings: Settings, event: dict[str, Any], redelivered: bool) -> None:
    if settings.fault_mode != "crash_after_commit" or redelivered:
        return
    if event["data"]["course_code"] != settings.fault_course_code:
        return
    os._exit(1)
    