from pathlib import Path
from typing import Any

import pytest
from pika.exceptions import NackError, UnroutableError

from common.events import InvalidEvent, parse_event
from scripts import publish_raw

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "fixtures" / "missing_student_id.json"


class FakeChannel:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.confirmed = False
        self.declared_exchanges: list[tuple[str, str, bool]] = []
        self.published: list[dict[str, Any]] = []

    def exchange_declare(self, exchange: str, exchange_type: str, durable: bool) -> None:
        self.declared_exchanges.append((exchange, exchange_type, durable))

    def confirm_delivery(self) -> None:
        self.confirmed = True

    def basic_publish(
        self,
        exchange: str,
        routing_key: str,
        body: bytes,
        properties: Any,
        mandatory: bool,
    ) -> None:
        assert self.confirmed is True
        if self.error is not None:
            raise self.error
        self.published.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "body": body,
                "properties": properties,
                "mandatory": mandatory,
            }
        )


class FakeConnection:
    def __init__(self, channel: FakeChannel) -> None:
        self._channel = channel

    def channel(self) -> FakeChannel:
        return self._channel

    def close(self) -> None:
        pass


def test_missing_student_id_fixture_fails_schema_validation() -> None:
    raw = FIXTURE_PATH.read_bytes()
    with pytest.raises(InvalidEvent, match="student_id"):
        parse_event(raw)


def test_publish_raw_sends_verbatim_bytes_persistent_and_mandatory(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    channel = FakeChannel()
    monkeypatch.setattr(publish_raw, "connect", lambda settings, attempts=2: FakeConnection(channel))
    env = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"}
    code = publish_raw.main(
        ["--exchange", "", "--routing-key", "finance.enrolled.q", "--file", str(FIXTURE_PATH)],
        env=env,
    )
    assert code == 0
    assert channel.declared_exchanges == []
    assert len(channel.published) == 1
    sent = channel.published[0]
    assert sent["exchange"] == ""
    assert sent["routing_key"] == "finance.enrolled.q"
    assert sent["body"] == FIXTURE_PATH.read_bytes()
    assert sent["mandatory"] is True
    assert sent["properties"].delivery_mode == 2
    assert sent["properties"].message_id == "0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90"
    assert "published" in capsys.readouterr().out


def test_publish_raw_declares_events_exchange_and_exits_2_on_unroutable(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    channel = FakeChannel(error=UnroutableError([]))
    monkeypatch.setattr(publish_raw, "connect", lambda settings, attempts=2: FakeConnection(channel))
    env = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"}
    code = publish_raw.main(
        [
            "--exchange",
            "academic.events",
            "--routing-key",
            "student.unknown",
            "--file",
            str(FIXTURE_PATH),
        ],
        env=env,
    )
    assert code == 2
    assert channel.declared_exchanges == [("academic.events", "topic", True)]
    assert "unroutable" in capsys.readouterr().err


def test_publish_raw_exits_1_on_nack_or_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"}
    missing_code = publish_raw.main(
        ["--exchange", "", "--routing-key", "q", "--file", "nonexistent-fixture.json"],
        env=env,
    )
    assert missing_code == 1

    channel = FakeChannel(error=NackError([]))
    monkeypatch.setattr(publish_raw, "connect", lambda settings, attempts=2: FakeConnection(channel))
    nack_code = publish_raw.main(
        ["--exchange", "", "--routing-key", "q", "--file", str(FIXTURE_PATH)],
        env=env,
    )
    assert nack_code == 1
    assert "publish failed" in capsys.readouterr().err


def test_publish_raw_handles_powershell_stripped_empty_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = FakeChannel()
    monkeypatch.setattr(publish_raw, "connect", lambda settings, attempts=2: FakeConnection(channel))
    env = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"}
    code = publish_raw.main(
        ["--exchange", "--routing-key", "finance.enrolled.q", "--file", str(FIXTURE_PATH)],
        env=env,
    )
    assert code == 0
    assert channel.published[0]["exchange"] == ""

