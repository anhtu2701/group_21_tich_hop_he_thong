import pymysql
import pytest

from common.idempotency import claim_event
from common.consumer import process_delivery

EVENT_ID = "7f0c6d1e-2b8a-4d1f-9c57-0a4f6d2b1e33"
QUEUE = "s1.finance.work"


class Settings:
    def __init__(self, fault_mode: str, fault_course_code: str, worker_id: str) -> None:
        self.fault_mode = fault_mode
        self.fault_course_code = fault_course_code
        self.worker_id = worker_id


class MemoryDB:
    def __init__(self) -> None:
        self.processed: set[tuple[str, str]] = set()
        self.charges: list[tuple] = []
        self.logs: list[dict] = []
        self._log_seq = 0
        self._pending_processed: set[tuple[str, str]] = set()
        self._pending_charges: list[tuple] = []
        self._pending_logs: list[dict] = []
        self._pending_status: dict[int, str] = {}

    def begin(self) -> None:
        return None

    def commit(self) -> None:
        self.processed.update(self._pending_processed)
        self.charges.extend(self._pending_charges)
        self.logs.extend(self._pending_logs)
        for log_id, status in self._pending_status.items():
            for row in self.logs:
                if row["id"] == log_id:
                    row["status"] = status
                    break
        self._clear_pending()

    def rollback(self) -> None:
        self._clear_pending()

    def cursor(self) -> "MemoryCursor":
        return MemoryCursor(self)

    def _clear_pending(self) -> None:
        self._pending_processed = set()
        self._pending_charges = []
        self._pending_logs = []
        self._pending_status = {}

    def statuses(self) -> list[str]:
        return [row["status"] for row in self.logs]


class MemoryCursor:
    def __init__(self, db: MemoryDB) -> None:
        self.db = db
        self.lastrowid = 0

    def execute(self, sql: str, params=None) -> None:
        text = " ".join(sql.split()).upper()
        if "SELECT" in text:
            raise AssertionError(sql)
        if "INSERT INTO PROCESSED_EVENTS" in text:
            key = (params[0], params[1])
            if key in self.db.processed or key in self.db._pending_processed:
                raise pymysql.err.IntegrityError(1062, "Duplicate entry")
            self.db._pending_processed.add(key)
            return
        if "INSERT INTO DELIVERY_LOG" in text:
            self.db._log_seq += 1
            self.lastrowid = self.db._log_seq
            self.db._pending_logs.append(
                {
                    "id": self.db._log_seq,
                    "event_id": params[0],
                    "service": params[1],
                    "worker_id": params[2],
                    "queue_name": params[3],
                    "redelivered": params[4],
                    "delivery_count": params[5],
                    "status": params[6],
                }
            )
            return
        if "UPDATE DELIVERY_LOG" in text:
            self.db._pending_status[params[1]] = params[0]
            return
        if "INSERT INTO TUITION_CHARGES" in text:
            self.db._pending_charges.append(params)
            return
        raise AssertionError(sql)

    def close(self) -> None:
        return None


class FakeChannel:
    def __init__(self) -> None:
        self.acked: list[int] = []

    def basic_ack(self, delivery_tag: int = 0, multiple: bool = False) -> None:
        self.acked.append(delivery_tag)


def make_event(course_code: str) -> dict:
    return {
        "event_id": EVENT_ID,
        "event_type": "student.enrolled",
        "version": 1,
        "data": {
            "enrollment_id": "ENR-3f9a1c2b7d4e",
            "student_id": "SV001",
            "student_name": "Sinh vien gia lap 001",
            "email": "sv001@example.test",
            "course_code": course_code,
            "credits": 3,
            "semester": "2026-1",
        },
    }


def charging_handler(calls: list[str]):
    def handler(cursor, event: dict) -> None:
        calls.append(event["event_id"])
        cursor.execute(
            "INSERT INTO tuition_charges (event_id, course_code) VALUES (%s, %s)",
            (event["event_id"], event["data"]["course_code"]),
        )

    return handler


def deliver(
    db: MemoryDB,
    channel: FakeChannel,
    settings: Settings,
    handler,
    course_code: str,
    delivery_tag: int,
    redelivered: bool,
    delivery_count: int,
) -> None:
    process_delivery(
        db,
        channel,
        delivery_tag,
        make_event(course_code),
        settings,
        "finance",
        QUEUE,
        handler,
        redelivered,
        delivery_count,
    )


def test_claim_event_uses_insert_and_only_swallows_duplicate_key() -> None:
    class RecordingCursor:
        def __init__(self, error: Exception | None = None) -> None:
            self.error = error
            self.calls: list[str] = []

        def execute(self, sql: str, params=None) -> None:
            self.calls.append(sql)
            if self.error is not None:
                raise self.error

    inserted = RecordingCursor()
    assert claim_event(inserted, "finance", EVENT_ID) is True
    assert len(inserted.calls) == 1
    assert inserted.calls[0].upper().startswith("INSERT INTO PROCESSED_EVENTS")
    assert "SELECT" not in inserted.calls[0].upper()

    duplicate = RecordingCursor(pymysql.err.IntegrityError(1062, "Duplicate entry"))
    assert claim_event(duplicate, "finance", EVENT_ID) is False

    other = RecordingCursor(pymysql.err.IntegrityError(1452, "Cannot add or update a child row"))
    with pytest.raises(pymysql.err.IntegrityError):
        claim_event(other, "finance", EVENT_ID)

    failed = RecordingCursor(RuntimeError("connection reset"))
    with pytest.raises(RuntimeError):
        claim_event(failed, "finance", EVENT_ID)


def test_duplicate_event_id_does_not_repeat_business_result() -> None:
    db = MemoryDB()
    channel = FakeChannel()
    calls: list[str] = []
    settings = Settings("none", "", "finance-worker-1")
    handler = charging_handler(calls)

    deliver(db, channel, settings, handler, "INT0001", 1, False, 0)
    deliver(db, channel, settings, handler, "INT0001", 2, True, 1)

    assert calls == [EVENT_ID]
    assert db.charges == [(EVENT_ID, "INT0001")]
    assert db.processed == {("finance", EVENT_ID)}
    assert ("finance-worker-1", EVENT_ID) not in db.processed
    assert db.statuses() == ["success", "duplicate"]
    assert channel.acked == [1, 2]
    assert db.logs[0]["worker_id"] == "finance-worker-1"
    assert db.logs[1]["worker_id"] == "finance-worker-1"


def test_crash_after_commit_redelivery_is_duplicate(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(code: int) -> None:
        raise SystemExit(code)

    monkeypatch.setattr("common.faults.os._exit", stop)
    db = MemoryDB()
    channel = FakeChannel()
    calls: list[str] = []
    settings = Settings("crash_after_commit", "INT0010", "finance-worker-2")
    handler = charging_handler(calls)

    with pytest.raises(SystemExit) as caught:
        deliver(db, channel, settings, handler, "INT0010", 1, False, 0)

    assert caught.value.code == 1
    assert calls == [EVENT_ID]
    assert db.charges == [(EVENT_ID, "INT0010")]
    assert db.processed == {("finance", EVENT_ID)}
    assert db.statuses() == ["success"]
    assert channel.acked == []

    deliver(db, channel, settings, handler, "INT0010", 2, True, 1)

    assert calls == [EVENT_ID]
    assert db.charges == [(EVENT_ID, "INT0010")]
    assert db.processed == {("finance", EVENT_ID)}
    assert db.statuses() == ["success", "duplicate"]
    assert channel.acked == [2]


def test_handler_error_rolls_back_claim_and_redelivery_succeeds() -> None:
    db = MemoryDB()
    channel = FakeChannel()
    calls: list[str] = []
    settings = Settings("none", "", "finance-worker-1")
    state = {"failed": False}

    def handler(cursor, event: dict) -> None:
        calls.append(event["event_id"])
        cursor.execute(
            "INSERT INTO tuition_charges (event_id, course_code) VALUES (%s, %s)",
            (event["event_id"], event["data"]["course_code"]),
        )
        if not state["failed"]:
            state["failed"] = True
            raise RuntimeError("temporary failure")

    with pytest.raises(RuntimeError, match="temporary failure"):
        deliver(db, channel, settings, handler, "INT0001", 1, False, 0)

    assert calls == [EVENT_ID]
    assert db.processed == set()
    assert db.charges == []
    assert db.statuses() == ["received"]
    assert channel.acked == []

    deliver(db, channel, settings, handler, "INT0001", 2, True, 1)

    assert calls == [EVENT_ID, EVENT_ID]
    assert db.processed == {("finance", EVENT_ID)}
    assert db.charges == [(EVENT_ID, "INT0001")]
    assert db.statuses() == ["received", "success"]
    assert channel.acked == [2]
