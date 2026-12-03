from typing import Any

import pytest

from common.config import load_settings
from lms import worker
from lms.handler import handle_enrolled


class FakeCursor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        self.calls.append((sql, params))


def test_handler_inserts_class_member_from_event(valid_event: dict[str, Any]) -> None:
    cursor = FakeCursor()
    handle_enrolled(cursor, valid_event)
    assert len(cursor.calls) == 1
    sql, params = cursor.calls[0]
    assert "INSERT INTO class_members" in sql
    assert params == ("SV001", "INT0001", "2026-1")


def test_handler_does_not_create_duplicate_member(valid_event: dict[str, Any]) -> None:
    cursor = FakeCursor()
    handle_enrolled(cursor, valid_event)
    sql, _ = cursor.calls[0]
    assert "ON DUPLICATE KEY UPDATE joined_at = joined_at" in sql


def test_handler_uses_utc_timestamp_and_parameters(valid_event: dict[str, Any]) -> None:
    cursor = FakeCursor()
    handle_enrolled(cursor, valid_event)
    sql, params = cursor.calls[0]
    assert "UTC_TIMESTAMP(3)" in sql
    assert "SV001" not in sql
    assert sql.count("%s") == len(params)


def test_worker_wires_lms_consumer(monkeypatch: pytest.MonkeyPatch) -> None:
    env = {
        "RABBITMQ_USER": "u",
        "RABBITMQ_PASSWORD": "p",
        "DB_NAME": "lms_db",
        "DB_USER": "lms_user",
        "DB_PASSWORD": "x",
        "WORKER_ID": "lms",
    }
    captured: dict[str, Any] = {}

    def fake_run_consumer(
        settings: Any,
        service: str,
        queue_name: str,
        dlq_name: str,
        handler: Any,
        binding_key: str | None = None,
    ) -> None:
        captured.update(
            service=service,
            queue=queue_name,
            dlq=dlq_name,
            handler=handler,
            binding_key=binding_key,
        )

    monkeypatch.setattr(worker, "load_settings", lambda: load_settings(env))
    monkeypatch.setattr(worker, "run_consumer", fake_run_consumer)
    worker.main()
    assert captured["service"] == "lms"
    assert captured["queue"] == "lms.enrolled.q"
    assert captured["dlq"] == "lms.enrolled.dlq"
    assert captured["binding_key"] == "student.enrolled"
    assert captured["handler"] is handle_enrolled
