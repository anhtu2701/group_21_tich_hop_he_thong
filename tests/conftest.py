import copy

import pytest

from common.config import load_settings


@pytest.fixture
def valid_event() -> dict:
    return {
        "event_id": "7f0c6d1e-2b8a-4d1f-9c57-0a4f6d2b1e33",
        "event_type": "student.enrolled",
        "version": 1,
        "occurred_at": "2026-11-29T14:00:00.000Z",
        "source": "academic",
        "data": {
            "enrollment_id": "ENR-3f9a1c2b7d4e",
            "student_id": "SV001",
            "student_name": "Sinh vien gia lap 001",
            "email": "sv001@example.test",
            "course_code": "INT0001",
            "credits": 3,
            "semester": "2026-1",
        },
    }


@pytest.fixture
def event_copy(valid_event):
    return lambda: copy.deepcopy(valid_event)


@pytest.fixture
def settings():
    return load_settings(
        {
            "RABBITMQ_USER": "u",
            "RABBITMQ_PASSWORD": "p",
            "DB_NAME": "finance_db",
            "DB_USER": "finance_user",
            "DB_PASSWORD": "x",
            "WORKER_ID": "finance-worker-1",
        }
    )
