# TC7: Sự kiện thiếu trường bắt buộc vào thẳng DLQ

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Đảm bảo các Finance Worker chạy bình thường (`FAULT_MODE=none`) và chạy `scripts.reset --yes`.
2. Dùng `scripts.publish_raw` gửi file `scripts/fixtures/missing_student_id.json` (thiếu trường `data.student_id`) trực tiếp vào queue `finance.enrolled.q` qua default exchange (`--exchange ""`).
3. Kiểm tra `finance_db.delivery_log` và xem nội dung DLQ bằng `scripts.dlq list --dlq finance.enrolled.dlq`.

## Kết quả mong đợi

- `parse_event` phát hiện thiếu trường bắt buộc (`InvalidEvent`), consumer cập nhật `delivery_log` thành `rejected` ngay ở `delivery_count=0` và gọi `basic_reject(requeue=False)`.
- Message đi thẳng sang `finance.enrolled.dlq` với `x-death[0].reason = "rejected"`, không thử lại.

## Kết quả thực tế

- `publish_raw.py` gửi thành công 389 bytes (`message_id=0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90`).
- `finance-worker-3` ghi đúng 1 dòng trong `finance_db.delivery_log` với `delivery_count=0`, `redelivered=0`, `status='rejected'`, `error='data.student_id: Field required'`.
- `scripts.dlq list --dlq finance.enrolled.dlq` đọc được nguyên vẹn message kèm header `x-death` có `"reason": "rejected"`, `"queue": "finance.enrolled.q"`.

## Bằng chứng

Output `publish_raw.py` và `scripts.dlq list`:

```text
published exchange='' routing_key='finance.enrolled.q' bytes=389 message_id=0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90
message_id=0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90
x-death=[{"count": 1, "reason": "rejected", "queue": "finance.enrolled.q", "time": "2026-12-04 23:51:04+00:00", "exchange": "", "routing-keys": ["finance.enrolled.q"]}]
body={
  "event_id": "0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90",
  "event_type": "student.enrolled",
  "version": 1,
  "occurred_at": "2026-12-05T00:00:00.000Z",
  "source": "academic",
  "data": {
    "enrollment_id": "ENR-0f4c7a9e5d2b",
    "student_name": "Sinh vien gia lap 001",
    "email": "sv001@example.test",
    "course_code": "INT0001",
    "credits": 2,
    "semester": "2026-1"
  }
}
```

Truy vấn `finance_db.delivery_log`:

```text
+-----+--------------------------------------+------------------+-------------+----------------+----------+---------------------------------+-------------------------+-------------------------+
| id  | event_id                             | worker_id        | redelivered | delivery_count | status   | error                           | received_at             | processed_at            |
+-----+--------------------------------------+------------------+-------------+----------------+----------+---------------------------------+-------------------------+-------------------------+
| 151 | 0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90 | finance-worker-3 |           0 |              0 | rejected | data.student_id: Field required | 2026-12-04 23:51:04.626 | 2026-12-04 23:51:04.636 |
+-----+--------------------------------------+------------------+-------------+----------------+----------+---------------------------------+-------------------------+-------------------------+
```

## Nhận xét

Message hỏng schema không thể tự sửa bằng retry nên bị từ chối vĩnh viễn ngay ở lần giao đầu tiên, tránh làm nghẽn vòng lặp xử lý của worker và cô lập riêng trong DLQ để kiểm tra nguyên nhân.

## Kết luận: PASS
