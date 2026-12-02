import dataclasses

import pymysql
import pytest

from common import db
from common.errors import ConfigError


def test_missing_db_config(settings):
    with pytest.raises(ConfigError, match="DB_NAME"):
        db.connect_db(dataclasses.replace(settings, db_name=""))


def test_connect_uses_manual_commit(monkeypatch, settings):
    seen = {}
    monkeypatch.setattr(db.pymysql, "connect", lambda **kw: seen.update(kw) or "conn")
    assert db.connect_db(settings) == "conn"
    assert seen["autocommit"] is False
    assert seen["charset"] == "utf8mb4"
    assert seen["database"] == "finance_db"


def test_connect_retries(monkeypatch, settings):
    calls = []

    def fake(**kw):
        calls.append(1)
        if len(calls) < 2:
            raise pymysql.err.OperationalError(2003, "down")
        return "conn"

    monkeypatch.setattr(db.pymysql, "connect", fake)
    monkeypatch.setattr(db.time, "sleep", lambda s: None)
    assert db.connect_db(settings, attempts=3) == "conn"
    assert len(calls) == 2
