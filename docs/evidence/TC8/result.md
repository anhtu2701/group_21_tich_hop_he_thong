# TC8: Lỗi tạm thời phục hồi (TC8a) và lỗi kéo dài vào DLQ rồi replay (TC8b)

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. **TC8a (`fail_times`, `FAULT_FAIL_TIMES=2`):** Bật lỗi cho mã `INT0010` trên 3 Finance Worker, chạy `scripts.reset --yes`, gửi 1 event `INT0010`, theo dõi `scripts.verify` và `finance_db.delivery_log`.
2. **TC8b (`fail_always`):** Bật `FAULT_MODE=fail_always` cho `INT0010`, chạy `scripts.reset --yes`, gửi 1 event `INT0010`, chờ message hết lượt retry rơi vào `finance.enrolled.dlq`.
3. Kiểm tra message trong DLQ bằng `scripts.dlq list --dlq finance.enrolled.dlq`.
4. Tắt `FAULT_MODE=none` trên 3 Finance Worker, chạy `scripts.dlq replay --dlq finance.enrolled.dlq --queue finance.enrolled.q --limit 10`, rồi kiểm chứng lại bằng `scripts.verify` và truy vấn SQL.

## Kết quả mong đợi

- **TC8a:** Event gặp 2 dòng `retry` (`delivery_count` 0 và 1) với độ trễ tăng dần rồi thành công (`success`) ở lần giao thứ 3 (`delivery_count=2`).
- **TC8b:** Với `x-delivery-limit=3`, event được giao tối đa 4 lần (`delivery_count` 0..3) đều `retry`, sau đó dead-letter vào `finance.enrolled.dlq` với `x-death[0].reason = "delivery_limit"`. Khi tắt lỗi và replay, worker xử lý `success` và chỉ tạo đúng 1 khoản học phí.

## Kết quả thực tế

- **TC8a:** Event `c88f5453-009b-48ef-bfd4-5adfcbb7264c` đi qua 2 lần `retry` (`23:48:17.482`, `23:48:19.520`, cách ~2.0s) rồi `success` ở lần 3 (`23:48:23.542`, cách ~4.0s). `tuition_charges` có đúng 1 dòng `UNPAID`, `verify.py` trả `RESULT: PASS`.
- **TC8b:** Event `c79693d4-5dcf-45d1-895d-902a5ea05319` được giao đúng **4 lần** (`delivery_count` từ `0` đến `3`) với khoảng cách tăng dần (~2.0s, ~4.0s, ~6.0s): `23:48:43.404` -> `23:48:45.432` -> `23:48:49.461` -> `23:48:55.506`, rồi rơi vào `finance.enrolled.dlq` (`reason="delivery_limit"`).
- Sau khi đặt `FAULT_MODE=none` và chạy `scripts.dlq replay`, output ghi nhận `replayed=1`; `finance-worker-2` xử lý `success` lúc `23:50:47.962` (`delivery_count=0`), tạo đúng 1 dòng `tuition_charges` và `verify.py` trả `RESULT: PASS`.

## Bằng chứng

### TC8a — `finance_db.delivery_log` và `tuition_charges`

```text
+-----+--------------------------------------+------------------+-------------+----------------+---------+---------------------------------------------------------+-------------------------+-------------------------+
| id  | event_id                             | worker_id        | redelivered | delivery_count | status  | error                                                   | received_at             | processed_at            |
+-----+--------------------------------------+------------------+-------------+----------------+---------+---------------------------------------------------------+-------------------------+-------------------------+
| 143 | c88f5453-009b-48ef-bfd4-5adfcbb7264c | finance-worker-3 |           0 |              0 | retry   | TransientError: injected fail_times at delivery_count 0 | 2026-12-04 23:48:17.482 | 2026-12-04 23:48:17.492 |
| 144 | c88f5453-009b-48ef-bfd4-5adfcbb7264c | finance-worker-2 |           1 |              1 | retry   | TransientError: injected fail_times at delivery_count 1 | 2026-12-04 23:48:19.520 | 2026-12-04 23:48:19.524 |
| 145 | c88f5453-009b-48ef-bfd4-5adfcbb7264c | finance-worker-1 |           1 |              2 | success | NULL                                                    | 2026-12-04 23:48:23.542 | 2026-12-04 23:48:23.547 |
+-----+--------------------------------------+------------------+-------------+----------------+---------+---------------------------------------------------------+-------------------------+-------------------------+

+-----+--------------------------------------+------------+-------------+---------+--------+
| id  | event_id                             | student_id | course_code | amount  | status |
+-----+--------------------------------------+------------+-------------+---------+--------+
| 140 | c88f5453-009b-48ef-bfd4-5adfcbb7264c | SV001      | INT0010     | 1000000 | UNPAID |
+-----+--------------------------------------+------------+-------------+---------+--------+
```

Output `scripts.verify` cho TC8a:

```text
scenario=s2 expected=1 expect_clean=False
[finance] PASS queue=finance.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: finance-worker-1=1
  stats: redelivered=2 duplicate=0 retry=2 rejected=0 received=0
  tuition_charges: ok=1/1 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: notification=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: analytics=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

### TC8b — `dlq.py list`, `dlq.py replay`, `delivery_log` và `verify.py`

```text
message_id=c79693d4-5dcf-45d1-895d-902a5ea05319
x-death=[{"count": 1, "reason": "delivery_limit", "queue": "finance.enrolled.q", "time": "2026-12-04 23:48:55+00:00", "exchange": "academic.events", "routing-keys": ["student.enrolled"]}]
body={"event_id": "c79693d4-5dcf-45d1-895d-902a5ea05319", "event_type": "student.enrolled", "version": 1, "occurred_at": "2026-12-04T23:48:43.345Z", "source": "academic", "data": {"enrollment_id": "ENR-552a3620b0b8", "student_id": "SV001", "student_name": "Sinh vien gia lap 001", "email": "sv001@example.test", "course_code": "INT0010", "credits": 2, "semester": "2026-1"}}
replayed=1
```

```text
+-----+--------------------------------------+------------------+-------------+----------------+---------+----------------------------------------------------------+-------------------------+-------------------------+
| id  | event_id                             | worker_id        | redelivered | delivery_count | status  | error                                                    | received_at             | processed_at            |
+-----+--------------------------------------+------------------+-------------+----------------+---------+----------------------------------------------------------+-------------------------+-------------------------+
| 146 | c79693d4-5dcf-45d1-895d-902a5ea05319 | finance-worker-3 |           0 |              0 | retry   | TransientError: injected fail_always at delivery_count 0 | 2026-12-04 23:48:43.404 | 2026-12-04 23:48:43.412 |
| 147 | c79693d4-5dcf-45d1-895d-902a5ea05319 | finance-worker-2 |           1 |              1 | retry   | TransientError: injected fail_always at delivery_count 1 | 2026-12-04 23:48:45.432 | 2026-12-04 23:48:45.435 |
| 148 | c79693d4-5dcf-45d1-895d-902a5ea05319 | finance-worker-1 |           1 |              2 | retry   | TransientError: injected fail_always at delivery_count 2 | 2026-12-04 23:48:49.461 | 2026-12-04 23:48:49.468 |
| 149 | c79693d4-5dcf-45d1-895d-902a5ea05319 | finance-worker-3 |           1 |              3 | retry   | TransientError: injected fail_always at delivery_count 3 | 2026-12-04 23:48:55.506 | 2026-12-04 23:48:55.509 |
| 150 | c79693d4-5dcf-45d1-895d-902a5ea05319 | finance-worker-2 |           0 |              0 | success | NULL                                                     | 2026-12-04 23:50:47.962 | 2026-12-04 23:50:47.969 |
+-----+--------------------------------------+------------------+-------------+----------------+---------+----------------------------------------------------------+-------------------------+-------------------------+

+-----+--------------------------------------+------------+-------------+---------+--------+
| id  | event_id                             | student_id | course_code | amount  | status |
+-----+--------------------------------------+------------+-------------+---------+--------+
| 141 | c79693d4-5dcf-45d1-895d-902a5ea05319 | SV001      | INT0010     | 1000000 | UNPAID |
+-----+--------------------------------------+------------+-------------+---------+--------+
```

Output `scripts.verify` cho TC8b sau replay:

```text
scenario=s2 expected=1 expect_clean=False
[finance] PASS queue=finance.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: finance-worker-2=1
  stats: redelivered=3 duplicate=0 retry=4 rejected=0 received=0
  tuition_charges: ok=1/1 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: notification=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: analytics=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

## Log khi chạy lại lúc review (2026-12-05)

Tú chạy lại bằng Claude Code theo đúng `docs/fault-tests.md`, kết quả đúng như mong đợi. Log của lần chạy lại: `tc8a-workers.log`, `tc8b-workers.log`, `tc8b-replay.log`. Event ID trong các file này khác với số liệu của lần chạy đầu ở trên.

## Nhận xét

Xác nhận hành vi thực tế trên RabbitMQ `4.4.1` khớp đúng thông số trong hợp đồng: `x-delivery-limit=3` giao tối đa 4 lần (`delivery_count` 0..3) với cơ chế delayed retry tăng dần (~2s, ~4s, ~6s) trước khi đưa vào DLQ; `notification` và `analytics` hoàn toàn không bị ảnh hưởng khi `finance` gặp lỗi.

## Kết luận: PASS
