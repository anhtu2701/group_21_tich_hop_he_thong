import json
import re
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

EVENT_TYPE = "student.enrolled"
SOURCE = "academic"
EVENT_VERSION = 1

_UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
_OCCURRED_AT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$")


class InvalidEvent(Exception):
    pass


class EnrollmentData(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    enrollment_id: Annotated[str, Field(pattern=r"^ENR-[0-9a-f]{12}$")]
    student_id: Annotated[str, Field(pattern=r"^SV\d{3}$")]
    student_name: Annotated[str, Field(min_length=1, max_length=100)]
    email: Annotated[str, Field(pattern=r"^[^@\s]+@example\.test$")]
    course_code: Annotated[str, Field(pattern=r"^INT\d{4}$")]
    credits: Annotated[int, Field(ge=1, le=10)]
    semester: Annotated[str, Field(pattern=r"^\d{4}-[1-3]$")]


class StudentEnrolled(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    event_id: str
    event_type: Literal["student.enrolled"]
    version: Literal[1]
    occurred_at: str
    source: Literal["academic"]
    data: EnrollmentData

    @field_validator("version", mode="before")
    @classmethod
    def _version_is_not_bool(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("must be the integer 1")
        return value

    @field_validator("event_id")
    @classmethod
    def _event_id_is_uuid_v4(cls, value: str) -> str:
        if not _UUID_V4.match(value):
            raise ValueError("must be a lowercase UUID v4")
        return value

    @field_validator("occurred_at")
    @classmethod
    def _occurred_at_is_utc(cls, value: str) -> str:
        if not _OCCURRED_AT.match(value):
            raise ValueError("must be ISO 8601 in UTC ending with Z")
        datetime.fromisoformat(value[:-1] + "+00:00")
        return value


def _describe(error: ValidationError) -> str:
    parts = []
    for item in error.errors(include_url=False, include_input=False):
        location = ".".join(str(part) for part in item["loc"]) or "event"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)


def _validate(candidate: Any) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise InvalidEvent("event must be a JSON object")
    try:
        return StudentEnrolled.model_validate(candidate).model_dump()
    except ValidationError as exc:
        raise InvalidEvent(_describe(exc)) from exc


def build_event(data: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    candidate = {
        "event_id": str(uuid.uuid4()),
        "event_type": EVENT_TYPE,
        "version": EVENT_VERSION,
        "occurred_at": now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z",
        "source": SOURCE,
        "data": data,
    }
    return _validate(candidate)


def parse_event(body: bytes) -> dict[str, Any]:
    try:
        candidate = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidEvent(f"body is not valid JSON: {exc}") from exc
    return _validate(candidate)
