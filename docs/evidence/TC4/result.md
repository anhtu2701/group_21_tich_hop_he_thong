# TC4: Kill worker trước khi gửi ack

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Khởi tạo lại 3 Finance Worker ở chế độ `pubsub` với `PROCESSING_DELAY_MS=5000`, `FAULT_MODE=none` và chạy `scripts.reset --yes`.
2. Gửi 3 sự kiện đăng ký qua `scripts.load --count 3 --semester 2026-1 --output artifacts/tc4-run.json`.
3. Theo dõi log của `finance-worker-1`; ngay khi thấy dòng `"status": "received"`, chạy `docker compose kill finance-worker-1`.
4. Chờ worker còn sống nhận lại message chưa được ack và đối chiếu bằng `scripts.verify` cùng truy vấn `finance_db.delivery_log` và `finance_db.tuition_charges`.

## Kết quả mong đợi

- Bản ghi `delivery_log` của `finance-worker-1` giữ nguyên trạng thái `received` (với `processed_at = NULL`).
- Broker phát hiện kết nối của `finance-worker-1` bị đóng khi chưa ack, giao lại message cho worker khác với `redelivered=true`, `delivery_count=1` và xử lý `success`.
- Đủ 3 event được xử lý thành công ở cả 3 service và bảng `tuition_charges` có đúng 3 khoản học phí `UNPAID`.

## Kết quả thực tế

- `finance-worker-1` nhận event `b6d75572-1454-464a-a049-2d36eb7ea0fe` lúc `2026-12-04 23:40:25.234` (dòng `id=128`, `status='received'`, `processed_at=NULL`) rồi bị `kill`.
- `finance-worker-3` nhận lại chính event `b6d75572-1454-464a-a049-2d36eb7ea0fe` lúc `2026-12-04 23:40:30.360` với `redelivered=1`, `delivery_count=1` và commit `status='success'` lúc `23:40:35.375` (`id=130`).
- `verify.py` trả `RESULT: PASS` cho cả `finance` (`3/3`), `notification` (`3/3`), `analytics` (`3/3`) và `tuition_charges: ok=3/3`.

## Bằng chứng

Output `scripts.verify`:

```text
scenario=s2 expected=3 expect_clean=False
[finance] PASS queue=finance.enrolled.q success=3/3 missing=0 duplicate_success=0
  workers: finance-worker-2=1, finance-worker-3=2
  stats: redelivered=1 duplicate=0 retry=0 rejected=0 received=1
  tuition_charges: ok=3/3 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=3/3 missing=0 duplicate_success=0
  workers: notification=3
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=3/3 missing=0 duplicate_success=0
  workers: analytics=3
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

Truy vấn `finance_db.delivery_log` và `finance_db.tuition_charges`:

```text
+-----+--------------------------------------+------------------+-------------+----------------+----------+-------------------------+-------------------------+
| id  | event_id                             | worker_id        | redelivered | delivery_count | status   | received_at             | processed_at            |
+-----+--------------------------------------+------------------+-------------+----------------+----------+-------------------------+-------------------------+
| 127 | 8ac564d0-7b0a-4d22-972d-432bbd7d706d | finance-worker-3 |           0 |              0 | success  | 2026-12-04 23:40:23.105 | 2026-12-04 23:40:28.128 |
| 128 | b6d75572-1454-464a-a049-2d36eb7ea0fe | finance-worker-1 |           0 |              0 | received | 2026-12-04 23:40:25.234 | NULL                    |
| 129 | cdf64929-1bec-40b7-8c37-d228c679a9a4 | finance-worker-2 |           0 |              0 | success  | 2026-12-04 23:40:27.310 | 2026-12-04 23:40:32.332 |
| 130 | b6d75572-1454-464a-a049-2d36eb7ea0fe | finance-worker-3 |           1 |              1 | success  | 2026-12-04 23:40:30.360 | 2026-12-04 23:40:35.375 |
+-----+--------------------------------------+------------------+-------------+----------------+----------+-------------------------+-------------------------+

+-----+--------------------------------------+------------+-------------+---------+--------+
| id  | event_id                             | student_id | course_code | amount  | status |
+-----+--------------------------------------+------------+-------------+---------+--------+
| 126 | 8ac564d0-7b0a-4d22-972d-432bbd7d706d | SV001      | INT0001     | 1000000 | UNPAID |
| 127 | cdf64929-1bec-40b7-8c37-d228c679a9a4 | SV003      | INT0003     | 2000000 | UNPAID |
| 128 | b6d75572-1454-464a-a049-2d36eb7ea0fe | SV002      | INT0002     | 1500000 | UNPAID |
+-----+--------------------------------------+------------+-------------+---------+--------+
```

## Log khi chạy lại lúc review (2026-12-05)

Tú chạy lại bằng Claude Code theo đúng `docs/fault-tests.md`, kết quả đúng như mong đợi. Log của lần chạy lại: `workers.log`. Event ID trong các file này khác với số liệu của lần chạy đầu ở trên.

## Nhận xét

Manual ack (`auto_ack=False`) kết hợp `prefetch=1` đảm bảo message không bị mất khi worker chết giữa chừng trước khi commit và ack; dòng `received` còn sót lại giúp truy vết chính xác worker nào đã gặp sự cố.

## Kết luận: PASS
