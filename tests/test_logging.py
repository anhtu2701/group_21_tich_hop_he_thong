import json

import pytest

from common.logging import FIELDS, log_event


def test_line_has_contract_fields_in_order(capsys):
    log_event(
        event_id="e",
        service="finance",
        worker_id="finance-worker-1",
        queue="q",
        redelivered=False,
        delivery_count=0,
        status="success",
        error=None,
    )
    line = capsys.readouterr().out
    assert line.endswith("\n") and line.count("\n") == 1
    record = json.loads(line)
    assert list(record) == ["ts", *FIELDS]
    assert record["ts"].endswith("Z") and len(record["ts"]) == 24
    assert record["redelivered"] is False
    assert record["error"] is None


def test_missing_fields_are_null(capsys):
    log_event(status="rejected")
    record = json.loads(capsys.readouterr().out)
    assert record["event_id"] is None
    assert record["status"] == "rejected"


def test_unknown_field_is_rejected():
    with pytest.raises(ValueError, match="foo"):
        log_event(foo=1)
