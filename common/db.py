import sys
import time

import pymysql
from pymysql.connections import Connection

from common.config import Settings
from common.errors import ConfigError

RETRY_INTERVAL_SECONDS = 2


def connect_db(settings: Settings, attempts: int = 10) -> Connection:
    missing = [
        name
        for name, value in (
            ("DB_NAME", settings.db_name),
            ("DB_USER", settings.db_user),
            ("DB_PASSWORD", settings.db_password),
        )
        if not value
    ]
    if missing:
        raise ConfigError(f"missing required environment variable {', '.join(missing)}")
    for attempt in range(1, attempts + 1):
        try:
            return pymysql.connect(
                host=settings.db_host,
                port=settings.db_port,
                user=settings.db_user,
                password=settings.db_password,
                database=settings.db_name,
                charset="utf8mb4",
                autocommit=False,
            )
        except pymysql.err.OperationalError as exc:
            if attempt == attempts:
                raise
            sys.stderr.write(f"mysql not ready (attempt {attempt}/{attempts}): {exc!r}\n")
            time.sleep(RETRY_INTERVAL_SECONDS)
    raise AssertionError("attempts must be at least 1")
