# common

Module dùng chung cho mọi service. Giao diện chuẩn nằm ở [docs/contracts.md](../docs/contracts.md) mục 8. Thư mục này không chứa tên queue của service nào.

## Dùng nhanh

Worker tối thiểu:

```python
from common.config import load_settings
from common.consumer import run_consumer
from common.errors import PermanentError, TransientError


def handle(cursor, event):
    data = event["data"]
    cursor.execute("INSERT INTO ... VALUES (%s)", (data["student_id"],))


def main():
    run_consumer(
        load_settings(),
        "analytics",
        "analytics.enrolled.q",
        "analytics.enrolled.dlq",
        handle,
        "student.enrolled",
    )


if __name__ == "__main__":
    main()
```

Chạy bằng `python -m analytics.worker`.

Quy tắc cho `handler(cursor, event)`:

- Chạy trong transaction do `run_consumer` quản lý. Không `commit`, không ack.
- `PermanentError`: lỗi không thử lại được, message vào DLQ ngay.
- `TransientError` và mọi lỗi khác: rollback, thử lại.
- `cursor` chỉ dùng trong database của chính service.

Publisher:

```python
from common.events import build_event
from common.rabbit import connect, declare_events_exchange

event = build_event({...})
```

`build_event` sinh `event_id`, `occurred_at` và kiểm tra schema. Gửi lại phải dùng đúng event đã lưu, không gọi lại `build_event`.

## Module

| Module | Nội dung |
|---|---|
| `config.py` | `load_settings()`, báo lỗi ngay khi thiếu hoặc sai biến môi trường |
| `logging.py` | `log_event(**fields)`, một dòng JSON trên stdout |
| `events.py` | `build_event`, `parse_event`, `InvalidEvent` |
| `errors.py` | `TransientError`, `PermanentError`, `ConfigError` |
| `rabbit.py` | `connect`, `declare_events_exchange`, `declare_consumer_queue` |
| `db.py` | `connect_db`, tự thử lại khi MySQL chưa sẵn sàng |
| `consumer.py` | `run_consumer`: nhận, ghi `delivery_log`, xử lý trong transaction, ack hoặc reject |
| `idempotency.py` | `claim_event(cursor, consumer_name, event_id)`: `False` nếu đã xử lý |
| `faults.py` | `fault_after_commit`: thoát tiến trình sau commit để kiểm thử giao lại |

## Vòng xử lý một message

1. Đọc `redelivered` và `x-delivery-count`, mở kết nối DB riêng cho lần giao này.
2. Ghi `delivery_log` trạng thái `received`, commit, in log.
3. Kiểm tra schema. Sai thì cập nhật `rejected`, `basic_reject(requeue=False)`.
4. Chờ `PROCESSING_DELAY_MS`.
5. Trong một transaction: chèn `processed_events` (`claim_event`), gọi handler, cập nhật `success`, commit. Nếu `event_id` đã có trong `processed_events` thì rollback, cập nhật `duplicate`, `basic_ack`, không gọi handler.
6. `fault_after_commit` (chỉ gây lỗi khi `FAULT_MODE=crash_after_commit`), rồi `basic_ack`.

Lỗi tạm thời: rollback, cập nhật `retry`, `basic_reject(requeue=True)`.

## Điểm mở rộng cho task sau

| Task | Sửa ở đâu |
|---|---|
| Retry, DLQ (THHT-17) | `process_delivery`: gọi hàm gây lỗi trước handler |
| Metrics (THHT-20) | `process_delivery`: đo thời gian và đếm theo `status` |
