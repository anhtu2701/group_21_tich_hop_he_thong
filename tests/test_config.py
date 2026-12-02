import pytest

from common.config import load_settings
from common.errors import ConfigError

BASE = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"}


def test_defaults():
    s = load_settings(BASE)
    assert (s.rabbitmq_host, s.rabbitmq_port) == ("rabbitmq", 5672)
    assert (s.db_host, s.db_port) == ("mysql", 3306)
    assert s.publish_mode == s.consume_mode == "pubsub"
    assert s.processing_delay_ms == 0
    assert s.tuition_per_credit == 500000
    assert (s.smtp_host, s.smtp_port) == ("mailpit", 1025)
    assert s.metrics_port == 9100
    assert s.fault_mode == "none"
    assert s.fault_fail_times == 2
    assert s.worker_id


@pytest.mark.parametrize("missing", ["RABBITMQ_USER", "RABBITMQ_PASSWORD"])
def test_missing_required(missing):
    env = {k: v for k, v in BASE.items() if k != missing}
    with pytest.raises(ConfigError, match=missing):
        load_settings(env)


def test_mode_propagates_to_both_sides():
    s = load_settings({**BASE, "MODE": "work_queue"})
    assert s.publish_mode == s.consume_mode == "work_queue"


def test_explicit_modes_override_mode():
    s = load_settings({**BASE, "MODE": "pubsub", "PUBLISH_MODE": "work_queue"})
    assert (s.publish_mode, s.consume_mode) == ("work_queue", "pubsub")


@pytest.mark.parametrize(
    "name,value",
    [
        ("MODE", "fanout"),
        ("FAULT_MODE", "explode"),
        ("RABBITMQ_PORT", "abc"),
        ("PROCESSING_DELAY_MS", "-1"),
        ("TUITION_PER_CREDIT", "0"),
    ],
)
def test_invalid_values(name, value):
    with pytest.raises(ConfigError, match=name):
        load_settings({**BASE, name: value})


def test_empty_string_uses_default():
    s = load_settings({**BASE, "FAULT_FAIL_TIMES": "", "MODE": ""})
    assert s.fault_fail_times == 2
    assert s.consume_mode == "pubsub"


def test_settings_are_immutable():
    s = load_settings(BASE)
    with pytest.raises(AttributeError):
        s.worker_id = "other"
