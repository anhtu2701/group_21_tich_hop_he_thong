# T05. Academic API và Publisher

| | |
|---|---|
| Jira | [THHT-11](https://tuahptit.atlassian.net/browse/THHT-11) |
| Ước lượng | 5 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T02](T02-ha-tang.md) (THHT-8), [T03](T03-module-chung.md) (THHT-9), [T04](T04-database.md) (THHT-10) |
| Đang chặn | [T09](T09-them-lms.md) (THHT-15), [T12](T12-outbox.md) (THHT-18), [T15](T15-tai-va-verify.md) (THHT-21) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-11-academic-publisher`.

## Mục tiêu

`POST /enrollments` lưu đăng ký và phát `student.enrolled` tin cậy ở cả 2 chế độ.

## File tạo hoặc sửa

```text
academic/__init__.py
academic/main.py
academic/schemas.py
academic/service.py
academic/repository.py
academic/publisher.py
tests/test_academic.py
docker-compose.yml
```

## Các bước

1. `schemas.py`: request gồm `student_id`, `course_code`, `semester` với regex theo hợp đồng.
2. `repository.py`: đọc sinh viên, học phần; chèn `enrollments`; chèn và cập nhật `published_events`.
3. `service.py`, theo thứ tự:
   1. Kiểm tra sinh viên và học phần (404).
   2. Sinh `enrollment_id = "ENR-" + uuid4().hex[:12]`.
   3. `build_event(...)`, lấy tên, email, tín chỉ từ DB.
   4. Một transaction: chèn `enrollments` và `published_events` trạng thái `pending`. Trùng khóa duy nhất thì rollback, trả 409.
   5. Commit rồi mới publish.
   6. Thành công: `published` và `published_at`. Thất bại: `failed`, `error`, trả 503.
4. `publisher.py`: mỗi lần publish mở một kết nối riêng, tránh dùng chung channel giữa các thread của FastAPI và lỗi kết nối rảnh bị đóng. Dùng `connect(settings, attempts=2)` để API không treo lâu.
   ```python
   def publish(settings: Settings, event: dict, mode: str) -> None:
       exchange, routing_key = route_for(mode)
       with closing(connect(settings, attempts=2)) as connection:
           channel = connection.channel()
           if exchange:
               declare_events_exchange(channel)
           channel.confirm_delivery()
           channel.basic_publish(
               exchange=exchange,
               routing_key=routing_key,
               body=json.dumps(event).encode(),
               properties=message_properties(event),
               mandatory=True,
           )
   ```
   `route_for`: `work_queue` trả `("", "s1.finance.work")`, `pubsub` trả `("academic.events", "student.enrolled")`. Chế độ khác thì dừng ngay khi khởi động.

   Bắt `pika.exceptions.UnroutableError`, `NackError`, `AMQPError` và chuyển thành một lỗi publish có lý do.
5. `main.py`: `POST /enrollments`, `GET /health`, mã trả về theo mục 4 của hợp đồng.
6. Compose: service `academic`, profile `core`, `PUBLISH_MODE: ${MODE:-pubsub}`, `DB_NAME: academic_db`, cổng `127.0.0.1:8000:8000`, command `uvicorn academic.main:app --host 0.0.0.0 --port 8000`.
7. Test: 404, 409, 422, publish lỗi trả 503 và ghi `failed` (giả lập publisher).

Publisher không khai báo queue và không biết tên subscriber nào. Riêng tên `s1.finance.work` là routing key của kịch bản (i).

## Thứ tự khởi động

Queue do consumer khai báo. Consumer phải chạy ít nhất một lần trước khi publish, nếu không `mandatory` trả message về và API trả 503. Khi chưa có T06, dùng đoạn chạy tạm gọi `declare_consumer_queue` để thử.

## Kiểm tra

```bash
MODE=pubsub docker compose --profile core up -d --build academic
curl -i -X POST http://localhost:8000/enrollments -H 'Content-Type: application/json' -d '{"student_id":"SV001","course_code":"INT0001","semester":"2026-1"}'
```

| Thử | Mong đợi |
|---|---|
| Gửi hợp lệ khi queue đã có | 201, queue tăng 1 message |
| Gửi lại y hệt | 409, không có message mới |
| `student_id` không tồn tại | 404 |
| `semester` = `2026-9` | 422 |
| Chưa có queue nào bind | 503, `published_events.status = failed` |
| `docker compose stop rabbitmq` rồi gửi | 503 |

Lưu Postman collection vào `docs/postman/`.

Sau 503, đăng ký đã được lưu nên gửi lại nhận 409. Đây là giới hạn đã biết; T12 (tùy chọn) giải quyết. Ghi vào phần hạn chế của báo cáo.

## Tiêu chí hoàn thành

- [ ] Gọi API bằng Postman thì message xuất hiện đúng queue
- [ ] Chạy được cả 2 chế độ chỉ bằng đổi `MODE`
- [ ] Publish không định tuyến được thì publisher ghi nhận lỗi
- [ ] Message có `delivery_mode=2` và `message_id=event_id`

## Lỗi thường gặp

- Publish trước khi commit.
- Quên `confirm_delivery()`, khiến lỗi không được báo về publisher.
- Nhận `email` hoặc `credits` từ client.

## Bàn giao

Báo người làm T15: URL API, mã trả về, bảng `published_events`.
