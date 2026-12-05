# TC2: Pub/Sub

- Ngày chạy: 2026-12-05 (chạy lại khi review, khoảng 14:17 giờ VN)
- Người chạy: Phương Anh (lần đầu); Tú chạy lại khi review bằng Claude Code. Log và số liệu dưới đây là của lần chạy lại
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Khởi động stack trên volume mới với `MODE=pubsub`, profile `core` và `pubsub`; chạy `scripts.reset --yes` và xóa hộp thư Mailpit.
2. `scripts.load --count 20 --semester 2026-1`.
3. `scripts.verify --scenario s2 --services finance,notification,analytics --expect-clean`.
4. Lấy binding của `academic.events`, số mail trong Mailpit và bảng `analytics_db.course_stats`.

## Kết quả mong đợi

Finance, Notification và Analytics mỗi service nhận đủ 20 event ID. Trong Finance, mỗi event ID chỉ được một trong ba worker xử lý.

## Kết quả thực tế

`verify-s2.log`:

```text
scenario=s2 expected=20 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: finance-worker-1=6, finance-worker-2=7, finance-worker-3=7
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=20/20 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: notification=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: analytics=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

`bindings.log`:

```text
source_name	destination_name	routing_key
academic.events	finance.enrolled.q	student.enrolled
academic.events	notification.enrolled.q	student.enrolled
academic.events	analytics.enrolled.q	student.enrolled
```

`mailpit-count.log`:

```text
mailpit_total=20
```

`analytics-count.log`:

```text
+-------------+----------+------------------+
| course_code | semester | enrollment_count |
+-------------+----------+------------------+
| INT0001     | 2026-1   |                2 |
| INT0002     | 2026-1   |                2 |
| INT0003     | 2026-1   |                2 |
| INT0004     | 2026-1   |                2 |
| INT0005     | 2026-1   |                2 |
| INT0006     | 2026-1   |                2 |
| INT0007     | 2026-1   |                2 |
| INT0008     | 2026-1   |                2 |
| INT0009     | 2026-1   |                2 |
| INT0010     | 2026-1   |                2 |
+-------------+----------+------------------+
+-----------------+
| total_processed |
+-----------------+
|              20 |
+-----------------+
```

## Bằng chứng

- `verify-s2.log`, `bindings.log`, `mailpit-count.log`, `analytics-count.log`
- `bindings.png`, `mailpit.png`, `analytics.png`: ảnh chụp từ lần chạy đầu của Phương Anh

## Nhận xét

Hệ thống kết hợp hai mô hình. Exchange `academic.events` đưa mỗi sự kiện đến ba queue độc lập, nên từng service nhận đủ 20 event ID. Bên trong queue Finance, ba worker cạnh tranh (6, 7, 7) và mỗi event ID chỉ có một lần success.

## Kết luận: PASS
