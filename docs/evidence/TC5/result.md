# TC5: Worker chết sau commit DB, trước khi gửi ack

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Khởi tạo lại 3 Finance Worker với `FAULT_MODE=crash_after_commit`, `FAULT_COURSE_CODE=INT0010`, `PROCESSING_DELAY_MS=0` và chạy `scripts.reset --yes`.
2. Gửi 1 sự kiện thuộc học phần `INT0010` bằng `scripts.load --count 1 --semester 2026-1 --course INT0010 --output artifacts/tc5-run.json`.
3. Chạy `scripts.verify` và truy vấn 3 bảng `delivery_log`, `processed_events`, `tuition_charges` trong `finance_db`.

## Kết quả mong đợi

- Lần giao đầu (`delivery_count=0`, `redelivered=0`) ghi `processed_events`, tạo học phí, cập nhật `delivery_log` thành `success` và commit, sau đó worker gọi `os._exit(1)` trước `basic_ack`.
- Broker giao lại message cho worker khác với `redelivered=1`, `delivery_count=1`; worker sau đụng khóa chính `processed_events`, rollback nghiệp vụ, ghi `delivery_log` thành `duplicate` và ack.
- Bảng `tuition_charges` chỉ có đúng 1 khoản học phí dù sự kiện được giao 2 lần.

## Kết quả thực tế

- `finance-worker-2` nhận lần giao đầu của `7ad43eb8-f24b-471a-9f68-2f2ee29ae855` lúc `23:40:57.533`, commit `success` lúc `23:40:57.548` rồi thoát trước khi ack.
- `finance-worker-3` nhận bản giao lại lúc `23:40:59.629` (`redelivered=1`, `delivery_count=1`), phát hiện trùng trong `processed_events` và ghi `status='duplicate'` lúc `23:40:59.641`.
- `tuition_charges` và `processed_events` mỗi bảng đều có đúng 1 dòng cho `7ad43eb8-f24b-471a-9f68-2f2ee29ae855`; `verify.py` đạt `RESULT: PASS`.

## Bằng chứng

Output `scripts.verify`:

```text
scenario=s2 expected=1 expect_clean=False
[finance] PASS queue=finance.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: finance-worker-2=1
  stats: redelivered=1 duplicate=1 retry=0 rejected=0 received=0
  tuition_charges: ok=1/1 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: notification=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=1/1 missing=0 duplicate_success=0
  workers: analytics=1
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

Truy vấn `finance_db.delivery_log`, `finance_db.processed_events` và `finance_db.tuition_charges`:

```text
+-----+--------------------------------------+------------------+-------------+----------------+-----------+-------------------------+-------------------------+
| id  | event_id                             | worker_id        | redelivered | delivery_count | status    | received_at             | processed_at            |
+-----+--------------------------------------+------------------+-------------+----------------+-----------+-------------------------+-------------------------+
| 131 | 7ad43eb8-f24b-471a-9f68-2f2ee29ae855 | finance-worker-2 |           0 |              0 | success   | 2026-12-04 23:40:57.533 | 2026-12-04 23:40:57.548 |
| 132 | 7ad43eb8-f24b-471a-9f68-2f2ee29ae855 | finance-worker-3 |           1 |              1 | duplicate | 2026-12-04 23:40:59.629 | 2026-12-04 23:40:59.641 |
+-----+--------------------------------------+------------------+-------------+----------------+-----------+-------------------------+-------------------------+

+---------------+--------------------------------------+-------------------------+
| consumer_name | event_id                             | processed_at            |
+---------------+--------------------------------------+-------------------------+
| finance       | 7ad43eb8-f24b-471a-9f68-2f2ee29ae855 | 2026-12-04 23:40:57.547 |
+---------------+--------------------------------------+-------------------------+

+-----+--------------------------------------+------------+-------------+---------+--------+
| id  | event_id                             | student_id | course_code | amount  | status |
+-----+--------------------------------------+------------+-------------+---------+--------+
| 129 | 7ad43eb8-f24b-471a-9f68-2f2ee29ae855 | SV001      | INT0010     | 1000000 | UNPAID |
+-----+--------------------------------------+------------+-------------+---------+--------+
```

## Log khi chạy lại lúc review (2026-12-05)

Tú chạy lại bằng Claude Code theo đúng `docs/fault-tests.md`, kết quả đúng như mong đợi. Log của lần chạy lại: `workers.log`. Event ID trong các file này khác với số liệu của lần chạy đầu ở trên.

## Nhận xét

Chứng minh đúng mô hình tích hợp at-least-once delivery kết hợp idempotent consumer qua khóa chính `(consumer_name, event_id)` trên bảng `processed_events`, không cần ràng buộc `UNIQUE` trên `tuition_charges.event_id`.

## Kết luận: PASS
