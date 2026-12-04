import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymysql
from pika.adapters.blocking_connection import BlockingConnection
from pika.exceptions import AMQPError, ChannelClosedByBroker
from pymysql.connections import Connection

from common.config import load_settings
from common.errors import ConfigError
from common.rabbit import connect

POLL_INTERVAL_SECONDS = 0.5
SETTLE_SECONDS = 3.0
DEFAULT_S2_SERVICES = ("finance", "notification", "analytics")
TRACKED_STATUSES = ("duplicate", "retry", "rejected", "received")


@dataclass(frozen=True)
class ServiceTarget:
    service: str
    database: str
    queue: str


@dataclass(frozen=True)
class DeliveryRow:
    event_id: str
    worker_id: str
    status: str
    redelivered: bool


@dataclass(frozen=True)
class ServiceReport:
    service: str
    queue: str
    expected_count: int
    success_count: int
    missing_ids: list[str]
    duplicate_success_ids: list[str]
    worker_counts: dict[str, int]
    redelivered_count: int
    status_counts: dict[str, int]
    check_charges: bool
    charge_ok_count: int
    missing_charge_ids: list[str]
    duplicate_charge_ids: list[str]
    clean_violations: list[str]
    passed: bool


@dataclass(frozen=True)
class VerificationReport:
    scenario: str
    expected_count: int
    expect_clean: bool
    run_errors: list[str]
    services: list[ServiceReport]
    passed: bool
    undrained: dict[str, int] = field(default_factory=dict)


S1_TARGET = ServiceTarget("finance", "finance_db", "s1.finance.work")
S2_TARGETS: dict[str, ServiceTarget] = {
    "finance": ServiceTarget("finance", "finance_db", "finance.enrolled.q"),
    "notification": ServiceTarget("notification", "notification_db", "notification.enrolled.q"),
    "analytics": ServiceTarget("analytics", "analytics_db", "analytics.enrolled.q"),
    "lms": ServiceTarget("lms", "lms_db", "lms.enrolled.q"),
}


def load_dotenv_file(dotenv_path: Path) -> dict[str, str]:
    if not dotenv_path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def resolve_host_env(env: Mapping[str, str] | None = None, dotenv_path: Path | None = None) -> dict[str, str]:
    merged: dict[str, str] = {}
    if env is None:
        merged.update(load_dotenv_file(dotenv_path or (ROOT / ".env")))
        merged.update(os.environ)
    else:
        merged.update(env)
    if not merged.get("RABBITMQ_HOST"):
        merged["RABBITMQ_HOST"] = "localhost"
    if not merged.get("DB_HOST"):
        merged["DB_HOST"] = "localhost"
    if not merged.get("DB_PORT"):
        merged["DB_PORT"] = "3307"
    return merged


def resolve_targets(scenario: str, services_arg: str | None) -> list[ServiceTarget]:
    if scenario == "s1":
        if services_arg is not None:
            names = [item.strip() for item in services_arg.split(",") if item.strip()]
            if names != ["finance"]:
                raise ValueError("scenario s1 only supports service 'finance'")
        return [S1_TARGET]
    if scenario != "s2":
        raise ValueError(f"unknown scenario {scenario!r}, expected 's1' or 's2'")

    raw_names = (
        [item.strip() for item in services_arg.split(",") if item.strip()]
        if services_arg is not None
        else list(DEFAULT_S2_SERVICES)
    )
    if not raw_names:
        raise ValueError("at least one service is required for scenario s2")

    seen: set[str] = set()
    targets: list[ServiceTarget] = []
    for name in raw_names:
        if name not in S2_TARGETS:
            allowed = ", ".join(S2_TARGETS)
            raise ValueError(f"unknown service {name!r}, expected one of {allowed}")
        if name in seen:
            raise ValueError(f"duplicate service {name!r} in --services")
        seen.add(name)
        targets.append(S2_TARGETS[name])
    return targets


def extract_expected_ids(run_data: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    requested = run_data.get("requested")
    if not isinstance(requested, int) or isinstance(requested, bool) or requested < 1:
        errors.append(f"invalid requested count: {requested!r}")

    failures = run_data.get("failures")
    if not isinstance(failures, list):
        errors.append("failures field must be a list")
    elif failures:
        errors.append(f"run contains {len(failures)} publish failure(s)")

    raw_events = run_data.get("events")
    if not isinstance(raw_events, list) or not raw_events:
        errors.append("run has no published events")
        return [], errors

    event_ids: list[str] = []
    seen: set[str] = set()
    duplicates_in_run: set[str] = set()
    for entry in raw_events:
        if not isinstance(entry, Mapping) or not isinstance(entry.get("event_id"), str) or not entry["event_id"]:
            errors.append(f"malformed event entry in run file: {entry!r}")
            continue
        event_id = entry["event_id"]
        if event_id in seen:
            duplicates_in_run.add(event_id)
        seen.add(event_id)
        event_ids.append(event_id)

    if duplicates_in_run:
        errors.append(f"duplicate event_id in run file: {', '.join(sorted(duplicates_in_run))}")
    if isinstance(requested, int) and not isinstance(requested, bool) and len(event_ids) != requested:
        errors.append(f"published events ({len(event_ids)}) != requested ({requested})")
    return event_ids, errors


def evaluate_service(
    target: ServiceTarget,
    expected_ids: Sequence[str],
    rows: Sequence[DeliveryRow],
    charge_counts: Mapping[str, int] | None,
    expect_clean: bool,
) -> ServiceReport:
    expected_set = set(expected_ids)
    success_per_id: dict[str, int] = {event_id: 0 for event_id in expected_set}
    worker_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {status: 0 for status in TRACKED_STATUSES}
    redelivered_count = 0

    for row in rows:
        if row.event_id not in expected_set:
            continue
        if row.redelivered:
            redelivered_count += 1
        if row.status == "success":
            success_per_id[row.event_id] += 1
            worker_counts[row.worker_id] = worker_counts.get(row.worker_id, 0) + 1
        elif row.status in status_counts:
            status_counts[row.status] += 1

    missing_ids = sorted(event_id for event_id, count in success_per_id.items() if count == 0)
    duplicate_success_ids = sorted(event_id for event_id, count in success_per_id.items() if count > 1)
    exact_success_count = sum(1 for count in success_per_id.values() if count == 1)

    check_charges = charge_counts is not None
    missing_charge_ids: list[str] = []
    duplicate_charge_ids: list[str] = []
    charge_ok_count = 0
    if charge_counts is not None:
        for event_id in expected_set:
            count = charge_counts.get(event_id, 0)
            if count == 0:
                missing_charge_ids.append(event_id)
            elif count > 1:
                duplicate_charge_ids.append(event_id)
            else:
                charge_ok_count += 1
        missing_charge_ids.sort()
        duplicate_charge_ids.sort()

    clean_violations: list[str] = []
    if expect_clean:
        if redelivered_count > 0:
            clean_violations.append(f"redelivered={redelivered_count}")
        for status in ("duplicate", "retry", "rejected"):
            if status_counts[status] > 0:
                clean_violations.append(f"{status}={status_counts[status]}")

    passed = (
        bool(expected_set)
        and not missing_ids
        and not duplicate_success_ids
        and not missing_charge_ids
        and not duplicate_charge_ids
        and not clean_violations
    )

    return ServiceReport(
        service=target.service,
        queue=target.queue,
        expected_count=len(expected_set),
        success_count=exact_success_count,
        missing_ids=missing_ids,
        duplicate_success_ids=duplicate_success_ids,
        worker_counts=dict(sorted(worker_counts.items())),
        redelivered_count=redelivered_count,
        status_counts=status_counts,
        check_charges=check_charges,
        charge_ok_count=charge_ok_count,
        missing_charge_ids=missing_charge_ids,
        duplicate_charge_ids=duplicate_charge_ids,
        clean_violations=clean_violations,
        passed=passed,
    )


def evaluate_run(
    scenario: str,
    run_data: Mapping[str, Any],
    targets: Sequence[ServiceTarget],
    rows_by_service: Mapping[str, Sequence[DeliveryRow]],
    charge_counts: Mapping[str, int] | None,
    expect_clean: bool = False,
) -> VerificationReport:
    expected_ids, run_errors = extract_expected_ids(run_data)
    if run_errors:
        return VerificationReport(
            scenario=scenario,
            expected_count=len(expected_ids),
            expect_clean=expect_clean,
            run_errors=run_errors,
            services=[],
            passed=False,
        )

    service_reports = [
        evaluate_service(
            target=target,
            expected_ids=expected_ids,
            rows=rows_by_service.get(target.service, ()),
            charge_counts=charge_counts if target.service == "finance" else None,
            expect_clean=expect_clean,
        )
        for target in targets
    ]
    passed = bool(service_reports) and all(report.passed for report in service_reports)
    return VerificationReport(
        scenario=scenario,
        expected_count=len(expected_ids),
        expect_clean=expect_clean,
        run_errors=[],
        services=service_reports,
        passed=passed,
    )


def has_pending_work(report: VerificationReport) -> bool:
    if report.run_errors or not report.services:
        return False
    return any(
        bool(service.missing_ids or service.missing_charge_ids)
        for service in report.services
    )


def connect_verifier(env: Mapping[str, str]) -> Connection:
    password = env.get("VERIFIER_DB_PASSWORD", "")
    if not password:
        raise ConfigError("missing required environment variable VERIFIER_DB_PASSWORD")
    try:
        port = int(env.get("DB_PORT", "3307"))
    except ValueError as exc:
        raise ConfigError(f"DB_PORT must be an integer, got {env.get('DB_PORT')!r}") from exc
    return pymysql.connect(
        host=env.get("DB_HOST", "localhost"),
        port=port,
        user=env.get("VERIFIER_DB_USER", "verifier"),
        password=password,
        charset="utf8mb4",
        autocommit=True,
    )


def fetch_delivery_rows(
    connection: Connection,
    target: ServiceTarget,
    expected_ids: Sequence[str],
) -> list[DeliveryRow]:
    if not expected_ids:
        return []
    placeholders = ", ".join(["%s"] * len(expected_ids))
    sql = (
        f"SELECT event_id, worker_id, status, redelivered "
        f"FROM {target.database}.delivery_log "
        f"WHERE queue_name = %s AND event_id IN ({placeholders})"
    )
    with closing(connection.cursor()) as cursor:
        cursor.execute(sql, (target.queue, *expected_ids))
        return [
            DeliveryRow(
                event_id=str(event_id),
                worker_id=str(worker_id),
                status=str(status),
                redelivered=bool(redelivered),
            )
            for event_id, worker_id, status, redelivered in cursor.fetchall()
        ]


def fetch_charge_counts(connection: Connection, expected_ids: Sequence[str]) -> dict[str, int]:
    if not expected_ids:
        return {}
    placeholders = ", ".join(["%s"] * len(expected_ids))
    sql = (
        f"SELECT event_id, COUNT(*) "
        f"FROM finance_db.tuition_charges "
        f"WHERE event_id IN ({placeholders}) "
        f"GROUP BY event_id"
    )
    with closing(connection.cursor()) as cursor:
        cursor.execute(sql, tuple(expected_ids))
        return {str(event_id): int(count) for event_id, count in cursor.fetchall()}


def read_queue_depths(connection: BlockingConnection, queues: Sequence[str]) -> dict[str, int]:
    depths: dict[str, int] = {}
    for queue in queues:
        channel = connection.channel()
        try:
            depths[queue] = channel.queue_declare(queue=queue, passive=True).method.message_count
        except ChannelClosedByBroker as exc:
            if exc.reply_code != 404:
                raise
            depths[queue] = 0
        finally:
            if channel.is_open:
                channel.close()
    return depths


def poll_verification(
    connection: Connection,
    scenario: str,
    run_data: Mapping[str, Any],
    targets: Sequence[ServiceTarget],
    timeout: float,
    expect_clean: bool,
    depth_reader: Callable[[Sequence[str]], dict[str, int]],
    settle_seconds: float = SETTLE_SECONDS,
) -> VerificationReport:
    expected_ids, run_errors = extract_expected_ids(run_data)
    if run_errors:
        return VerificationReport(
            scenario=scenario,
            expected_count=len(expected_ids),
            expect_clean=expect_clean,
            run_errors=run_errors,
            services=[],
            passed=False,
        )

    deadline = time.monotonic() + max(timeout, settle_seconds)
    needs_finance = any(target.service == "finance" for target in targets)
    previous: VerificationReport | None = None
    stable_since = time.monotonic()
    while True:
        rows_by_service = {
            target.service: fetch_delivery_rows(connection, target, expected_ids)
            for target in targets
        }
        charges = fetch_charge_counts(connection, expected_ids) if needs_finance else None
        report = evaluate_run(
            scenario=scenario,
            run_data=run_data,
            targets=targets,
            rows_by_service=rows_by_service,
            charge_counts=charges,
            expect_clean=expect_clean,
        )
        depths = depth_reader([target.queue for target in targets])
        undrained = {queue: depth for queue, depth in depths.items() if depth > 0}
        busy = has_pending_work(report) or bool(undrained)
        now = time.monotonic()
        if busy or report != previous:
            stable_since = now
        previous = report
        if not busy and now - stable_since >= settle_seconds:
            return report
        if now >= deadline:
            return replace(report, passed=report.passed and not undrained, undrained=undrained)
        time.sleep(POLL_INTERVAL_SECONDS)


def format_report(report: VerificationReport) -> str:
    lines = [
        f"scenario={report.scenario} expected={report.expected_count} expect_clean={report.expect_clean}"
    ]
    for err in report.run_errors:
        lines.append(f"run_error: {err}")

    for svc in report.services:
        status_label = "PASS" if svc.passed else "FAIL"
        lines.append(
            f"[{svc.service}] {status_label} queue={svc.queue} "
            f"success={svc.success_count}/{svc.expected_count} "
            f"missing={len(svc.missing_ids)} duplicate_success={len(svc.duplicate_success_ids)}"
        )
        workers_summary = (
            ", ".join(f"{worker}={count}" for worker, count in svc.worker_counts.items())
            if svc.worker_counts
            else "none"
        )
        lines.append(f"  workers: {workers_summary}")
        lines.append(
            f"  stats: redelivered={svc.redelivered_count} "
            f"duplicate={svc.status_counts['duplicate']} "
            f"retry={svc.status_counts['retry']} "
            f"rejected={svc.status_counts['rejected']} "
            f"received={svc.status_counts['received']}"
        )
        if svc.check_charges:
            lines.append(
                f"  tuition_charges: ok={svc.charge_ok_count}/{svc.expected_count} "
                f"missing={len(svc.missing_charge_ids)} duplicate={len(svc.duplicate_charge_ids)}"
            )
        if svc.missing_ids:
            lines.append(f"  missing_ids: {', '.join(svc.missing_ids)}")
        if svc.duplicate_success_ids:
            lines.append(f"  duplicate_success_ids: {', '.join(svc.duplicate_success_ids)}")
        if svc.missing_charge_ids:
            lines.append(f"  missing_charge_ids: {', '.join(svc.missing_charge_ids)}")
        if svc.duplicate_charge_ids:
            lines.append(f"  duplicate_charge_ids: {', '.join(svc.duplicate_charge_ids)}")
        if svc.clean_violations:
            lines.append(f"  clean_violations: {', '.join(svc.clean_violations)}")

    for queue, depth in report.undrained.items():
        lines.append(f"queue_not_drained: {queue} messages={depth}")

    lines.append("RESULT: PASS" if report.passed else "RESULT: FAIL")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="verify")
    parser.add_argument("--run", required=True)
    parser.add_argument("--scenario", required=True, choices=("s1", "s2"))
    parser.add_argument("--services", default=None)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--expect-clean", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = parse_args(argv)
    if args.timeout < 0:
        sys.stderr.write("--timeout must be non-negative\n")
        return 2
    try:
        targets = resolve_targets(args.scenario, args.services)
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    run_path = Path(args.run)
    if not run_path.is_file():
        sys.stderr.write(f"run file not found: {run_path}\n")
        return 2
    try:
        run_data = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.stderr.write(f"invalid JSON in {run_path}: {exc}\n")
        return 2
    if not isinstance(run_data, Mapping):
        sys.stderr.write(f"run file root must be a JSON object: {run_path}\n")
        return 2

    _, precheck_errors = extract_expected_ids(run_data)
    if precheck_errors:
        report = evaluate_run(args.scenario, run_data, targets, {}, None, args.expect_clean)
        sys.stdout.write(format_report(report))
        return 1

    resolved_env = resolve_host_env(env)
    try:
        with closing(connect_verifier(resolved_env)) as connection:
            with closing(connect(load_settings(resolved_env), attempts=2)) as broker:
                report = poll_verification(
                    connection=connection,
                    scenario=args.scenario,
                    run_data=run_data,
                    targets=targets,
                    timeout=args.timeout,
                    expect_clean=args.expect_clean,
                    depth_reader=lambda queues: read_queue_depths(broker, queues),
                )
    except (ConfigError, pymysql.MySQLError, AMQPError, OSError) as exc:
        sys.stderr.write(f"verification could not complete: {type(exc).__name__}: {exc}\n")
        return 2
    sys.stdout.write(format_report(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
