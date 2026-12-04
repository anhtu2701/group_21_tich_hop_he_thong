import json
import threading
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pika.exceptions import ChannelClosedByBroker

from scripts import load, reset, verify
from scripts.verify import (
    DeliveryRow,
    S1_TARGET,
    S2_TARGETS,
    evaluate_run,
    format_report,
    resolve_targets,
)


def make_run(ids: list[str], requested: int | None = None, failures: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "run_id": "run-test",
        "requested": len(ids) if requested is None else requested,
        "events": [{"event_id": event_id, "course_code": "INT0001"} for event_id in ids],
        "failures": [] if failures is None else failures,
    }


def test_s1_passes_when_all_events_have_single_success_and_charge() -> None:
    ids = ["id-1", "id-2", "id-3"]
    rows = [
        DeliveryRow("id-1", "finance-worker-1", "success", False),
        DeliveryRow("id-2", "finance-worker-2", "success", False),
        DeliveryRow("id-3", "finance-worker-1", "success", False),
    ]
    charges = {"id-1": 1, "id-2": 1, "id-3": 1}
    report = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges, expect_clean=True)
    assert report.passed is True
    svc = report.services[0]
    assert svc.worker_counts == {"finance-worker-1": 2, "finance-worker-2": 1}
    assert svc.missing_ids == []
    assert svc.duplicate_success_ids == []
    assert "RESULT: PASS" in format_report(report)


def test_s2_passes_when_all_subscribers_have_complete_event_set() -> None:
    ids = ["id-1", "id-2"]
    targets = resolve_targets("s2", "finance,notification,analytics,lms")
    rows_by_service = {
        "finance": [
            DeliveryRow("id-1", "finance-worker-1", "success", False),
            DeliveryRow("id-2", "finance-worker-3", "success", False),
        ],
        "notification": [
            DeliveryRow("id-1", "notification", "success", False),
            DeliveryRow("id-2", "notification", "success", False),
        ],
        "analytics": [
            DeliveryRow("id-1", "analytics", "success", False),
            DeliveryRow("id-2", "analytics", "success", False),
        ],
        "lms": [
            DeliveryRow("id-1", "lms", "success", False),
            DeliveryRow("id-2", "lms", "success", False),
        ],
    }
    report = evaluate_run("s2", make_run(ids), targets, rows_by_service, {"id-1": 1, "id-2": 1})
    assert report.passed is True
    assert len(report.services) == 4


def test_empty_run_never_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty_file = tmp_path / "run-empty.json"
    empty_file.write_text(
        json.dumps({"run_id": "empty", "requested": 0, "events": [], "failures": []}),
        encoding="utf-8",
    )
    code = verify.main(["--run", str(empty_file), "--scenario", "s1"], env={})
    output = capsys.readouterr().out
    assert code == 1
    assert "RESULT: FAIL" in output


def test_run_with_publish_failures_fails_immediately() -> None:
    run_data = make_run(
        ["id-1"],
        requested=2,
        failures=[{"student_id": "SV002", "course_code": "INT0001", "status_code": 503, "error": "down"}],
    )
    report = evaluate_run("s1", run_data, [S1_TARGET], {"finance": []}, {})
    assert report.passed is False
    assert any("publish failure" in err for err in report.run_errors)


def test_missing_event_id_is_detected_and_listed() -> None:
    ids = ["id-1", "id-2", "id-3"]
    rows = [
        DeliveryRow("id-1", "finance-worker-1", "success", False),
        DeliveryRow("id-3", "finance-worker-2", "success", False),
    ]
    charges = {"id-1": 1, "id-2": 1, "id-3": 1}
    report = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges)
    assert report.passed is False
    assert report.services[0].missing_ids == ["id-2"]
    assert "missing_ids: id-2" in format_report(report)


def test_duplicate_success_row_is_detected_and_listed() -> None:
    ids = ["id-1", "id-2"]
    rows = [
        DeliveryRow("id-1", "finance-worker-1", "success", False),
        DeliveryRow("id-1", "finance-worker-2", "success", True),
        DeliveryRow("id-2", "finance-worker-1", "success", False),
    ]
    charges = {"id-1": 1, "id-2": 1}
    report = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges)
    assert report.passed is False
    assert report.services[0].duplicate_success_ids == ["id-1"]
    assert "duplicate_success_ids: id-1" in format_report(report)


def test_missing_or_duplicate_tuition_charge_fails() -> None:
    ids = ["id-1", "id-2", "id-3"]
    rows = [
        DeliveryRow("id-1", "finance-worker-1", "success", False),
        DeliveryRow("id-2", "finance-worker-1", "success", False),
        DeliveryRow("id-3", "finance-worker-1", "success", False),
    ]
    charges = {"id-1": 1, "id-3": 2}
    report = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges)
    assert report.passed is False
    svc = report.services[0]
    assert svc.missing_charge_ids == ["id-2"]
    assert svc.duplicate_charge_ids == ["id-3"]


def test_redelivery_and_duplicate_pass_without_expect_clean_but_fail_with_expect_clean() -> None:
    ids = ["id-1"]
    rows = [
        DeliveryRow("id-1", "finance-worker-1", "retry", False),
        DeliveryRow("id-1", "finance-worker-2", "success", True),
        DeliveryRow("id-1", "finance-worker-3", "duplicate", True),
    ]
    charges = {"id-1": 1}

    relaxed = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges, expect_clean=False)
    assert relaxed.passed is True
    assert relaxed.services[0].redelivered_count == 2
    assert relaxed.services[0].status_counts["retry"] == 1
    assert relaxed.services[0].status_counts["duplicate"] == 1

    strict = evaluate_run("s1", make_run(ids), [S1_TARGET], {"finance": rows}, charges, expect_clean=True)
    assert strict.passed is False
    assert strict.services[0].clean_violations == ["redelivered=2", "duplicate=1", "retry=1"]


def test_s2_detects_missing_id_on_single_subscriber() -> None:
    ids = ["id-1", "id-2"]
    targets = [S2_TARGETS["finance"], S2_TARGETS["notification"], S2_TARGETS["analytics"]]
    rows_by_service = {
        "finance": [
            DeliveryRow("id-1", "finance-worker-1", "success", False),
            DeliveryRow("id-2", "finance-worker-1", "success", False),
        ],
        "notification": [
            DeliveryRow("id-1", "notification", "success", False),
        ],
        "analytics": [
            DeliveryRow("id-1", "analytics", "success", False),
            DeliveryRow("id-2", "analytics", "success", False),
        ],
    }
    report = evaluate_run("s2", make_run(ids), targets, rows_by_service, {"id-1": 1, "id-2": 1})
    assert report.passed is False
    by_name = {svc.service: svc for svc in report.services}
    assert by_name["finance"].passed is True
    assert by_name["analytics"].passed is True
    assert by_name["notification"].passed is False
    assert by_name["notification"].missing_ids == ["id-2"]


def test_resolve_targets_rejects_invalid_service_combinations() -> None:
    with pytest.raises(ValueError):
        resolve_targets("s1", "notification")
    with pytest.raises(ValueError):
        resolve_targets("s2", "finance,unknown")
    with pytest.raises(ValueError):
        resolve_targets("s2", "finance,finance")


def test_build_enrollment_pairs_enforces_uniqueness_and_limits() -> None:
    all_pairs = load.build_enrollment_pairs(200)
    assert len(all_pairs) == 200
    assert len(set(all_pairs)) == 200

    single_course = load.build_enrollment_pairs(20, course="INT0010")
    assert len(single_course) == 20
    assert len(set(single_course)) == 20
    assert all(course == "INT0010" for _, course in single_course)

    with pytest.raises(ValueError):
        load.build_enrollment_pairs(201)
    with pytest.raises(ValueError):
        load.build_enrollment_pairs(21, course="INT0010")
    with pytest.raises(ValueError):
        load.validate_semester("2026-9")


def test_load_main_returns_nonzero_when_any_request_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            (201, {"enrollment_id": "ENR-000000000001", "event_id": "ev-1"}, None),
            (503, None, "broker unavailable"),
        ]
    )
    monkeypatch.setattr(load, "post_enrollment", lambda *args, **kwargs: next(responses))
    out_file = tmp_path / "run.json"
    code = load.main(["--count", "2", "--semester", "2026-1", "--output", str(out_file)])
    assert code == 1
    saved = json.loads(out_file.read_text(encoding="utf-8"))
    assert saved["requested"] == 2
    assert len(saved["events"]) == 1
    assert len(saved["failures"]) == 1


class FakeResetCursor:
    def __init__(self, has_outbox: bool = True) -> None:
        self.has_outbox = has_outbox
        self.queries: list[str] = []

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        self.queries.append(sql)

    def fetchone(self) -> tuple[int]:
        return (1 if self.has_outbox else 0,)

    def close(self) -> None:
        pass


class FakeResetDB:
    def __init__(self, has_outbox: bool = True) -> None:
        self.cursor_instance = FakeResetCursor(has_outbox)
        self.committed = False

    def cursor(self) -> FakeResetCursor:
        return self.cursor_instance

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        pass


class FakePurgeChannel:
    def __init__(self, existing: set[str], purged: list[str], declared_passive: list[str]) -> None:
        self.existing = existing
        self.purged = purged
        self.declared_passive = declared_passive
        self.is_open = True

    def queue_declare(self, queue: str, passive: bool = False) -> None:
        assert passive is True
        self.declared_passive.append(queue)
        if queue not in self.existing:
            self.is_open = False
            raise ChannelClosedByBroker(404, f"NOT_FOUND - no queue '{queue}'")

    def queue_purge(self, queue: str) -> None:
        self.purged.append(queue)

    def close(self) -> None:
        self.is_open = False


class FakePurgeConnection:
    def __init__(self, existing: set[str]) -> None:
        self.existing = existing
        self.purged: list[str] = []
        self.declared_passive: list[str] = []

    def channel(self) -> FakePurgeChannel:
        return FakePurgeChannel(self.existing, self.purged, self.declared_passive)


def test_reset_requires_yes_flag(capsys: pytest.CaptureFixture[str]) -> None:
    code = reset.main([])
    assert code == 2
    assert "--yes" in capsys.readouterr().err


def test_reset_clears_outbox_before_published_events_and_keeps_seed_tables() -> None:
    fake_db = FakeResetDB(has_outbox=True)
    cleared = reset.clear_databases(fake_db)
    assert fake_db.committed is True
    assert cleared[0] == "academic_db.outbox"
    assert cleared[1] == "academic_db.published_events"
    assert cleared[2] == "academic_db.enrollments"
    assert all("students" not in item and "courses" not in item for item in cleared)


def test_reset_purges_only_existing_queues_passively() -> None:
    conn = FakePurgeConnection({"s1.finance.work", "s1.finance.work.dlq"})
    purged = reset.purge_existing_queues(conn)
    assert purged == ["s1.finance.work", "s1.finance.work.dlq"]
    assert len(conn.declared_passive) == len(reset.KNOWN_QUEUES)


def test_load_over_real_http_and_verify_polling_cycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    created_ids: list[str] = []

    class EnrollmentHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            assert self.path == "/enrollments"
            assert payload["semester"] == "2026-1"
            event_id = str(uuid4())
            created_ids.append(event_id)
            body = json.dumps({"enrollment_id": f"ENR-{uuid4().hex[:12]}", "event_id": event_id}).encode("utf-8")
            self.send_response(201)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), EnrollmentHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        run_path = tmp_path / "http-run.json"
        exit_code = load.main(
            [
                "--count",
                "3",
                "--semester",
                "2026-1",
                "--base-url",
                f"http://127.0.0.1:{port}",
                "--output",
                str(run_path),
            ]
        )
        assert exit_code == 0
        assert len(created_ids) == 3
    finally:
        server.shutdown()
        server.server_close()

    poll_calls = 0

    class PollCursor:
        def __init__(self) -> None:
            self.rows: list[tuple[Any, ...]] = []

        def execute(self, sql: str, params: tuple[Any, ...]) -> None:
            nonlocal poll_calls
            if "delivery_log" in sql:
                poll_calls += 1
                visible = created_ids[:2] if poll_calls == 1 else created_ids
                self.rows = [
                    (event_id, f"finance-worker-{(idx % 3) + 1}", "success", 0)
                    for idx, event_id in enumerate(visible)
                ]
            else:
                visible = created_ids[:2] if poll_calls <= 1 else created_ids
                self.rows = [(event_id, 1) for event_id in visible]

        def fetchall(self) -> list[tuple[Any, ...]]:
            return self.rows

        def close(self) -> None:
            pass

    class PollConnection:
        def cursor(self) -> PollCursor:
            return PollCursor()

        def close(self) -> None:
            pass

    capsys.readouterr()
    run_data = json.loads(run_path.read_text(encoding="utf-8"))
    report = verify.poll_verification(
        connection=PollConnection(),
        scenario="s1",
        run_data=run_data,
        targets=[S1_TARGET],
        timeout=5.0,
        expect_clean=True,
        depth_reader=drained,
        settle_seconds=0.0,
    )
    assert poll_calls >= 2
    assert report.passed is True
    assert report.services[0].success_count == 3



def drained(queues: Sequence[str]) -> dict[str, int]:
    return {queue: 0 for queue in queues}


class StaticCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows
        self.result: list[tuple[Any, ...]] = []

    def execute(self, sql: str, params: tuple[Any, ...]) -> None:
        self.result = self.rows if "delivery_log" in sql else [("id-1", 1)]

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.result

    def close(self) -> None:
        pass


class StaticConnection:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def cursor(self) -> StaticCursor:
        return StaticCursor(self.rows)


def poll_once(connection: StaticConnection, depth_reader: Any, settle_seconds: float) -> verify.VerificationReport:
    return verify.poll_verification(
        connection=connection,
        scenario="s1",
        run_data=make_run(["id-1"]),
        targets=[S1_TARGET],
        timeout=0.0,
        expect_clean=True,
        depth_reader=depth_reader,
        settle_seconds=settle_seconds,
    )


def test_undrained_queue_fails_even_when_all_events_succeeded() -> None:
    connection = StaticConnection([("id-1", "finance-worker-1", "success", 0)])
    report = poll_once(connection, lambda queues: {queue: 1 for queue in queues}, 0.0)
    assert report.passed is False
    assert "queue_not_drained: s1.finance.work messages=1" in format_report(report)


def test_late_duplicate_delivery_is_caught_during_settle_window() -> None:
    rows: list[tuple[Any, ...]] = [("id-1", "finance-worker-1", "success", 0)]
    reads = 0

    def redeliver_after_first_read(queues: Sequence[str]) -> dict[str, int]:
        nonlocal reads
        reads += 1
        if reads == 1:
            rows.append(("id-1", "finance-worker-2", "duplicate", 1))
        return drained(queues)

    report = poll_once(StaticConnection(rows), redeliver_after_first_read, 0.6)
    assert report.passed is False
    assert report.services[0].status_counts["duplicate"] == 1


def test_read_queue_depths_reports_ready_messages_and_ignores_missing_queues() -> None:
    class Channel:
        is_open = True

        def queue_declare(self, queue: str, passive: bool) -> Any:
            assert passive is True
            if queue == "absent":
                self.is_open = False
                raise ChannelClosedByBroker(404, "NOT_FOUND")
            return SimpleNamespace(method=SimpleNamespace(message_count=2))

        def close(self) -> None:
            self.is_open = False

    connection = SimpleNamespace(channel=Channel)
    assert verify.read_queue_depths(connection, ["present", "absent"]) == {"present": 2, "absent": 0}
