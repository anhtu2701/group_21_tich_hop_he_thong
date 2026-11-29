# T03. Module dùng chung

| | |
|---|---|
| Jira | [THHT-9](https://tuahptit.atlassian.net/browse/THHT-9) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T01](T01-thiet-ke.md) (THHT-7) |
| Đang chặn | [T05](T05-academic-publisher.md) (THHT-11), [T06](T06-finance-worker.md) (THHT-12), [T07](T07-notification.md) (THHT-13), [T08](T08-analytics.md) (THHT-14) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-9-module-chung`.

## Mục tiêu

Mọi service dùng chung cách kết nối, khai báo topology, validate, log và vòng lặp consume.

## File tạo hoặc sửa

```text
common/__init__.py
common/config.py
common/logging.py
common/events.py
common/errors.py
common/rabbit.py
common/db.py
common/consumer.py
tests/test_events.py
```

Giao diện phải đúng mục 8 của `docs/contracts.md`.

## Các bước

1. `config.py`: dataclass `Settings` bất biến, `load_settings()` đọc biến môi trường ở mục 9. Thiếu biến bắt buộc thì ném lỗi ngay khi khởi động.
2. `logging.py`: `log_event` in một dòng JSON theo mục 7, `ts` là UTC.
3. `events.py`: model pydantic strict cho schema v1, bỏ qua trường lạ.
   - `build_event(data)` sinh `event_id` bằng `uuid4`, `occurred_at` theo UTC, rồi validate.
   - `parse_event(body)` trả dict hợp lệ hoặc ném `InvalidEvent` kèm tên trường sai.
4. `errors.py`: `TransientError`, `PermanentError`.
5. `rabbit.py`:
   - `connect(settings, attempts=30)`: thử lại, mỗi lần cách 2 giây.
   - `declare_events_exchange(channel)`: `academic.events`, topic, durable.
   - `declare_consumer_queue(channel, queue, dlq, binding_key=None)`:
   ```python
   def declare_consumer_queue(channel, queue: str, dlq: str, binding_key: str | None = None) -> None:
       channel.exchange_declare(exchange=DLX, exchange_type="direct", durable=True)
       channel.queue_declare(queue=dlq, durable=True, arguments={"x-queue-type": "quorum"})
       channel.queue_bind(queue=dlq, exchange=DLX, routing_key=queue)
       channel.queue_declare(queue=queue, durable=True, arguments=queue_arguments(queue))
       if binding_key:
           declare_events_exchange(channel)
           channel.queue_bind(queue=queue, exchange=EVENTS_EXCHANGE, routing_key=binding_key)
   ```
   `queue_arguments` trả đúng bảng argument ở mục 2 của hợp đồng.
6. `db.py`: `connect_db(settings)` dùng PyMySQL, `autocommit=False`, charset `utf8mb4`.
7. `consumer.py`: `run_consumer(...)`, mỗi lần giao mở một kết nối DB:

| Bước | Hành động |
|---|---|
| 1 | Đọc `redelivered`, `delivery_count = int((properties.headers or {}).get("x-delivery-count", 0))` |
| 2 | Chèn `delivery_log` trạng thái `received`, commit, ghi log stdout |
| 3 | `parse_event`. Nếu `InvalidEvent`: cập nhật `rejected`, `basic_reject(requeue=False)` |
| 4 | Chờ `PROCESSING_DELAY_MS` |
| 5 | Mở transaction, gọi `handler(cursor, event)`, cập nhật log thành `success`, commit |
| 6 | `basic_ack` |
| Lỗi khác | rollback, cập nhật `retry`, `basic_reject(requeue=True)` |

   - `basic_qos(prefetch_count=1)`, `auto_ack=False`.
   - Mất kết nối thì kết nối lại và khai báo lại topology.
   - Không ghi được log vào DB (DB chết) thì vẫn log stdout và reject để thử lại.
   - Body không parse được thì `event_id` trong log là `message_id` nếu có, không thì null.
8. `tests/test_events.py`: event hợp lệ; thiếu từng trường bắt buộc; sai kiểu `credits`; sai `semester`; email sai đuôi; có trường lạ; body không phải JSON.

T10, T11, T14 sẽ mở rộng `consumer.py`. Tách từng bước thành hàm nhỏ để thêm được mà không viết lại.

## Kiểm tra

```bash
make venv
.venv/bin/python -m pytest -q
```

Thử khai báo topology trên broker thật bằng một đoạn chạy tạm (không commit):

```bash
docker compose exec rabbitmq rabbitmqctl list_queues name type arguments
docker compose exec rabbitmq rabbitmqctl list_bindings
```

- Khai báo 2 lần liên tiếp không lỗi.
- Broker chấp nhận các argument `x-delayed-retry-*`. Chấp nhận khai báo chưa chứng minh retry hoạt động, T11 sẽ kiểm chứng hành vi.
- In `properties.headers` ở lần giao đầu và lần giao lại để xác nhận `x-delivery-count`. Ghi kết quả vào PR.

Test tích hợp phần ghi DB cần bảng của T04. Phối hợp với người làm T04.

## Tiêu chí hoàn thành

- [ ] Service khác import và dùng được
- [ ] Event sai schema bị phát hiện với lý do rõ ràng
- [ ] Log đúng định dạng chung
- [ ] Unit test pass
- [ ] `common/` không chứa tên queue của service nào

## Lỗi thường gặp

- Ack trước khi commit.
- Dùng chung một channel `pika` giữa nhiều thread. `pika` không thread-safe.
- Xử lý quá lâu trong callback làm lỡ heartbeat. Giữ `PROCESSING_DELAY_MS` ở mức vài giây.

## Bàn giao

Ghi trong PR một ví dụ gọi `run_consumer` tối thiểu cho người làm T06, T07, T08.
