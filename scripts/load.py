import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STUDENT_IDS = tuple(f"SV{index:03d}" for index in range(1, 21))
COURSE_CODES = tuple(f"INT{index:04d}" for index in range(1, 11))
SEMESTER_PATTERN = re.compile(r"^\d{4}-[1-3]$")
COURSE_PATTERN = re.compile(r"^INT\d{4}$")
REQUEST_TIMEOUT_SECONDS = 10


def validate_semester(semester: str) -> str:
    if not SEMESTER_PATTERN.match(semester):
        raise ValueError(f"invalid semester {semester!r}, expected YYYY-1..3")
    return semester


def resolve_courses(course: str | None) -> tuple[str, ...]:
    if course is None:
        return COURSE_CODES
    if not COURSE_PATTERN.match(course) or course not in COURSE_CODES:
        raise ValueError(f"invalid course {course!r}, expected one of INT0001..INT0010")
    return (course,)


def build_enrollment_pairs(count: int, course: str | None = None) -> list[tuple[str, str]]:
    if count < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    courses = resolve_courses(course)
    max_pairs = len(STUDENT_IDS) * len(courses)
    if count > max_pairs:
        raise ValueError(f"count={count} exceeds maximum unique pairs ({max_pairs})")
    pairs = [
        (STUDENT_IDS[student_idx], courses[(student_idx + round_idx) % len(courses)])
        for round_idx in range(len(courses))
        for student_idx in range(len(STUDENT_IDS))
    ]
    return pairs[:count]


def post_enrollment(
    base_url: str,
    student_id: str,
    course_code: str,
    semester: str,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> tuple[int | None, dict[str, Any] | None, str | None]:
    url = f"{base_url.rstrip('/')}/enrollments"
    payload = json.dumps(
        {
            "student_id": student_id,
            "course_code": course_code,
            "semester": semester,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            body = json.loads(raw)
            return response.status, body, None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, None, raw
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def build_artifact_path(artifacts_dir: Path, now: datetime | None = None) -> Path:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    candidate = artifacts_dir / f"run-{stamp}.json"
    if not candidate.exists():
        return candidate
    return artifacts_dir / f"run-{stamp}-{uuid4().hex[:6]}.json"


def execute_load(
    count: int,
    semester: str,
    base_url: str,
    course: str | None = None,
    sender: Any = None,
) -> dict[str, Any]:
    validate_semester(semester)
    pairs = build_enrollment_pairs(count, course)
    send = post_enrollment if sender is None else sender
    run_id = f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    events: list[dict[str, str]] = []
    failures: list[dict[str, Any]] = []

    for student_id, course_code in pairs:
        status_code, body, error = send(base_url, student_id, course_code, semester)
        if status_code == 201 and isinstance(body, dict) and isinstance(body.get("event_id"), str):
            events.append({"event_id": body["event_id"], "course_code": course_code})
        else:
            failures.append(
                {
                    "student_id": student_id,
                    "course_code": course_code,
                    "status_code": status_code,
                    "error": error if error is not None else json.dumps(body),
                }
            )

    return {
        "run_id": run_id,
        "requested": count,
        "events": events,
        "failures": failures,
    }


def write_artifact(artifact: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    return output_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="load")
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--semester", default="2026-1")
    parser.add_argument("--course", default=None)
    parser.add_argument(
        "--base-url",
        default=os.environ.get("ACADEMIC_BASE_URL", "http://localhost:8000"),
    )
    parser.add_argument("--output", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        artifact = execute_load(
            count=args.count,
            semester=args.semester,
            base_url=args.base_url,
            course=args.course,
        )
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    target = Path(args.output) if args.output else build_artifact_path(ROOT / "artifacts")
    written = write_artifact(artifact, target)
    published = len(artifact["events"])
    failed = len(artifact["failures"])
    sys.stdout.write(
        f"artifact={written} run_id={artifact['run_id']} "
        f"requested={artifact['requested']} published={published} failures={failed}\n"
    )
    if failed or published != artifact["requested"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
