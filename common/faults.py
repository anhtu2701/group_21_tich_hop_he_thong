import os


def _configured(settings, attr: str, env_name: str) -> str:
    if hasattr(settings, attr):
        value = getattr(settings, attr)
        if value is not None:
            return str(value)
    return os.environ.get(env_name, "")


def fault_after_commit(settings, event: dict, redelivered: bool) -> None:
    course_code = event["data"]["course_code"]
    mode = _configured(settings, "fault_mode", "FAULT_MODE")
    fault_course = _configured(settings, "fault_course_code", "FAULT_COURSE_CODE")
    if mode == "crash_after_commit" and course_code == fault_course and not redelivered:
        # Cố ý thoát trước ack để broker giao lại message đã commit.
        os._exit(1)
