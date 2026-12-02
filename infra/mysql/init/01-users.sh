#!/bin/bash
set -euo pipefail

MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot <<SQL
CREATE USER IF NOT EXISTS 'verifier'@'%' IDENTIFIED BY '${VERIFIER_DB_PASSWORD}';
SQL

create_service_db() {
  MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot <<SQL
CREATE DATABASE IF NOT EXISTS ${1}_db CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS '${1}_user'@'%' IDENTIFIED BY '${2}';
GRANT SELECT, INSERT, UPDATE, DELETE ON ${1}_db.* TO '${1}_user'@'%';
GRANT SELECT ON ${1}_db.* TO 'verifier'@'%';
SQL
}

create_service_db academic "$ACADEMIC_DB_PASSWORD"
create_service_db finance "$FINANCE_DB_PASSWORD"
create_service_db notification "$NOTIFICATION_DB_PASSWORD"
create_service_db analytics "$ANALYTICS_DB_PASSWORD"
create_service_db lms "$LMS_DB_PASSWORD"
