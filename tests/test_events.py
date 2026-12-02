import json

import pytest

from common.events import InvalidEvent, build_event, parse_event


def body(event: dict) -> bytes:
    return json.dumps(event).encode()


def test_valid_event_round_trips(valid_event):
    assert parse_event(body(valid_event)) == valid_event


def test_unknown_fields_are_ignored(valid_event):
    valid_event["extra"] = 1
    valid_event["data"]["note"] = "x"
    parsed = parse_event(body(valid_event))
    assert "extra" not in parsed
    assert "note" not in parsed["data"]


@pytest.mark.parametrize("field", ["event_id", "event_type", "version", "occurred_at", "source", "data"])
def test_missing_top_level_field(valid_event, field):
    del valid_event[field]
    with pytest.raises(InvalidEvent, match=field):
        parse_event(body(valid_event))


@pytest.mark.parametrize(
    "field",
    ["enrollment_id", "student_id", "student_name", "email", "course_code", "credits", "semester"],
)
def test_missing_data_field(valid_event, field):
    del valid_event["data"][field]
    with pytest.raises(InvalidEvent, match=f"data.{field}"):
        parse_event(body(valid_event))


@pytest.mark.parametrize(
    "path,value",
    [
        (("data", "credits"), "3"),
        (("data", "credits"), 3.0),
        (("data", "credits"), True),
        (("data", "credits"), 0),
        (("data", "credits"), 11),
        (("data", "semester"), "2026-4"),
        (("data", "semester"), "2026-0"),
        (("data", "semester"), "26-1"),
        (("data", "email"), "sv001@gmail.com"),
        (("data", "email"), "sv001@example.test.vn"),
        (("data", "student_id"), "SV1"),
        (("data", "course_code"), "INT01"),
        (("data", "enrollment_id"), "ENR-xyz"),
        (("data", "student_name"), ""),
        (("data", "student_name"), "a" * 101),
        (("event_type",), "student.dropped"),
        (("version",), 2),
        (("version",), True),
        (("source",), "finance"),
        (("event_id",), "not-a-uuid"),
        (("event_id",), "7f0c6d1e-2b8a-1d1f-9c57-0a4f6d2b1e33"),
        (("occurred_at",), "2026-11-29 14:00:00"),
        (("occurred_at",), "2026-11-29T14:00:00+07:00"),
        (("occurred_at",), "2026-13-29T14:00:00Z"),
        (("data",), "text"),
    ],
)
def test_invalid_values(valid_event, path, value):
    target = valid_event
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(InvalidEvent):
        parse_event(body(valid_event))


@pytest.mark.parametrize("raw", [b"not json", b"", b"\xff\xfe", b"[]", b"null", b"3"])
def test_non_event_bodies(raw):
    with pytest.raises(InvalidEvent):
        parse_event(raw)


def test_error_names_every_bad_field(valid_event):
    valid_event["data"]["credits"] = 99
    valid_event["data"]["semester"] = "bad"
    with pytest.raises(InvalidEvent) as info:
        parse_event(body(valid_event))
    assert "data.credits" in str(info.value)
    assert "data.semester" in str(info.value)


def test_build_event_generates_valid_unique_events(valid_event):
    first = build_event(valid_event["data"])
    second = build_event(valid_event["data"])
    assert first["event_id"] != second["event_id"]
    assert first["occurred_at"].endswith("Z")
    assert parse_event(body(first)) == first


def test_build_event_rejects_bad_data(valid_event):
    valid_event["data"]["credits"] = 0
    with pytest.raises(InvalidEvent):
        build_event(valid_event["data"])
