# Hợp đồng chung

Nguồn chuẩn cho tên, định dạng và giao diện giữa các thành phần. **Đã chốt ở THHT-7**, do nhóm trưởng thực hiện, cả nhóm thống nhất làm theo. Muốn đổi thì sửa file này trong PR và được cả nhóm đồng ý. Lý do thiết kế và sơ đồ: [design.md](design.md).

> Chưa được kiểm chứng trên broker thật. T03 và T11 phải xác nhận hành vi các tham số queue trên RabbitMQ đang chạy.

## 1. Kiến trúc

```text
Kịch bản (i), MODE=work_queue
Academic --> default exchange --> s1.finance.work --> finance-worker-1..3

Kịch bản (ii), MODE=pubsub
Academic --> academic.events (topic) --key student.enrolled--> finance.enrolled.q       --> finance-worker-1..3
                                                          |--> notification.enrolled.q --> notification
                                                          |--> analytics.enrolled.q    --> analytics
                                                          `--> lms.enrolled.q          --> lms (thêm sau)

Mỗi queue chính --lỗi--> academic.dlx (direct) --> DLQ riêng
```

## 2. Exchange và queue

| Exchange | Loại | Durable | Ai khai báo |
|---|---|---|---|
| `academic.events` | topic | có | Publisher và consumer Pub/Sub (tham số giống nhau) |
| `academic.dlx` | direct | có | Consumer |

| Queue chính | DLQ | Binding vào `academic.events` | Chủ sở hữu |
|---|---|---|---|
| `s1.finance.work` | `s1.finance.work.dlq` | không (default exchange) | `finance/` |
| `finance.enrolled.q` | `finance.enrolled.dlq` | `student.enrolled` | `finance/` |
| `notification.enrolled.q` | `notification.enrolled.dlq` | `student.enrolled` | `notification/` |
| `analytics.enrolled.q` | `analytics.enrolled.dlq` | `student.enrolled` | `analytics/` |
| `lms.enrolled.q` | `lms.enrolled.dlq` | `student.enrolled` | `lms/` |

DLQ bind vào `academic.dlx` với routing key **bằng tên queue chính**.

Tham số queue chính:

| Argument | Giá trị |
|---|---|
| `x-queue-type` | `quorum` |
| `x-delivery-limit` | `3` |
| `x-dead-letter-exchange` | `academic.dlx` |
| `x-dead-letter-routing-key` | tên queue chính |
| `x-delayed-retry-type` | `failed` |
| `x-delayed-retry-min` | `2000` |
| `x-delayed-retry-max` | `10000` |

DLQ: `x-queue-type=quorum`.

Các tham số này được khai báo đầy đủ ngay từ đầu (T03), vì queue đã tồn tại thì không đổi được argument (`PRECONDITION_FAILED`).

`x-delivery-limit=3` được kỳ vọng cho tối đa 4 lần giao (1 lần đầu, 3 lần lại). Phải đếm thực tế trong TC8.

## 3. Message

| Thuộc tính AMQP | Giá trị |
|---|---|
| `delivery_mode` | `2` (persistent) |
| `content_type` | `application/json` |
| `message_id` | bằng `event_id` |
| `type` | `student.enrolled` |

Routing key: `student.enrolled` (kịch bản ii) hoặc `s1.finance.work` (kịch bản i).

### Event schema, version 1

```json
{
  "event_id": "7f0c6d1e-2b8a-4d1f-9c57-0a4f6d2b1e33",
  "event_type": "student.enrolled",
  "version": 1,
  "occurred_at": "2026-11-29T14:00:00.000Z",
  "source": "academic",
  "data": {
    "enrollment_id": "ENR-3f9a1c2b7d4e",
    "student_id": "SV001",
    "student_name": "Sinh vien gia lap 001",
    "email": "sv001@example.test",
    "course_code": "INT0001",
    "credits": 3,
    "semester": "2026-1"
  }
}
```

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `event_id` | string | UUID v4 |
| `event_type` | string | đúng `student.enrolled` |
| `version` | int | đúng `1` |
| `occurred_at` | string | ISO 8601, UTC |
| `source` | string | đúng `academic` |
| `data.enrollment_id` | string | `ENR-` và 12 ký tự hex |
| `data.student_id` | string | `SV` và 3 chữ số |
| `data.student_name` | string | 1–100 ký tự |
| `data.email` | string | đuôi `@example.test` |
| `data.course_code` | string | `INT` và 4 chữ số |
| `data.credits` | int | 1–10 |
| `data.semester` | string | `^\d{4}-[1-3]$` |

Trường bắt buộc thiếu hoặc sai kiểu: event không hợp lệ. Trường lạ: bỏ qua.

## 4. API Academic

`POST /enrollments`, cổng `8000`.

```json
{ "student_id": "SV001", "course_code": "INT0001", "semester": "2026-1" }
```

| Mã | Khi nào | Body |
|---|---|---|
| 201 | Chế độ trực tiếp đã lưu và publish thành công. Khi bật outbox, đăng ký và sự kiện chờ gửi đã cùng commit | `{"enrollment_id": "...", "event_id": "..."}` |
| 404 | Sinh viên hoặc học phần không tồn tại | `{"detail": "..."}` |
| 409 | Đăng ký trùng | `{"detail": "..."}` |
| 422 | Dữ liệu sai định dạng | mặc định của FastAPI |
| 503 | Chế độ trực tiếp đã lưu đăng ký nhưng publish thất bại | `{"detail": "...", "enrollment_id": "...", "event_id": "..."}` |

`GET /health` trả `{"status": "ok"}`.

## 5. Database

Một MySQL, năm database.

| Database | User |
|---|---|
| `academic_db` | `academic_user` |
| `finance_db` | `finance_user` |
| `notification_db` | `notification_user` |
| `analytics_db` | `analytics_user` |
| `lms_db` | `lms_user` |

`verifier` có quyền `SELECT` trên cả năm, chỉ dùng cho script kiểm thử.

### academic_db

| Bảng | Cột |
|---|---|
| `students` | `student_id` VARCHAR(10) PK, `full_name` VARCHAR(100), `email` VARCHAR(120) UNIQUE |
| `courses` | `course_code` VARCHAR(10) PK, `course_name` VARCHAR(150), `credits` TINYINT |
| `enrollments` | `enrollment_id` VARCHAR(16) PK, `student_id` FK, `course_code` FK, `semester` CHAR(6), `created_at` DATETIME(3); UNIQUE(`student_id`,`course_code`,`semester`) |
| `published_events` | `event_id` CHAR(36) PK, `enrollment_id` VARCHAR(16), `mode` VARCHAR(16), `payload` JSON, `status` VARCHAR(16) (`pending`,`published`,`failed`), `error` TEXT NULL, `created_at` DATETIME(3), `published_at` DATETIME(3) NULL |
| `outbox` | `id` BIGINT AUTO_INCREMENT PK, `event_id` CHAR(36) UNIQUE FK đến `published_events`, `payload` JSON, `created_at` DATETIME(3), `sent_at` DATETIME(3) NULL, `last_error` TEXT NULL |

Khi bật outbox, API ghi cả ba bảng `enrollments`, `published_events` và `outbox` trong cùng transaction. Relay đọc tối đa 50 dòng có `sent_at IS NULL` theo thứ tự `id` mỗi lượt, nghỉ một giây giữa hai lượt. Mỗi lần gửi dùng payload trong outbox và mode đã lưu trong `published_events`. Lỗi publish được ghi vào `last_error` và sự kiện tiếp tục ở trạng thái `pending`. Sau confirm, relay ghi `sent_at`, xóa `last_error` và cập nhật `published_events` thành `published` trong cùng transaction. Nếu relay dừng giữa confirm và commit, lần gửi tiếp theo dùng lại cùng `event_id`. Các dòng `failed` của chế độ trực tiếp nằm ngoài outbox.

Volume MySQL mới tự chạy `infra/mysql/init/04-outbox.sql`. Với volume đang có dữ liệu, chạy hai lệnh sau từ PowerShell trước khi bật outbox. File SQL dùng `CREATE TABLE IF NOT EXISTS` và giữ nguyên dữ liệu hiện có.

```powershell
docker compose up -d --wait mysql
docker compose exec -T mysql sh -c 'export MYSQL_PWD=$MYSQL_ROOT_PASSWORD; exec mysql -uroot < /docker-entrypoint-initdb.d/04-outbox.sql'
```

### Bảng chung trong database của mọi consumer

| Bảng | Cột |
|---|---|
| `delivery_log` | `id` BIGINT AUTO_INCREMENT PK, `event_id` VARCHAR(64) NULL, `service` VARCHAR(32), `worker_id` VARCHAR(64), `queue_name` VARCHAR(64), `redelivered` BOOLEAN, `delivery_count` INT, `status` VARCHAR(16), `error` TEXT NULL, `received_at` DATETIME(3), `processed_at` DATETIME(3) NULL |
| `processed_events` | `consumer_name` VARCHAR(32), `event_id` CHAR(36), `processed_at` DATETIME(3); PK(`consumer_name`,`event_id`) |

`consumer_name` là tên **service** (`finance`), không phải tên worker. Mọi worker của một service dùng chung.

### Bảng nghiệp vụ

| Database.Bảng | Cột |
|---|---|
| `finance_db.tuition_charges` | `id` PK AI, `event_id` CHAR(36), `enrollment_id` VARCHAR(16), `student_id` VARCHAR(10), `course_code` VARCHAR(10), `semester` CHAR(6), `credits` TINYINT, `unit_price` DECIMAL(12,0), `amount` DECIMAL(12,0), `status` VARCHAR(16) DEFAULT `UNPAID`, `created_at` DATETIME(3) |
| `notification_db.sent_notifications` | `id` PK AI, `event_id` CHAR(36), `recipient` VARCHAR(120), `subject` VARCHAR(200), `sent_at` DATETIME(3) |
| `analytics_db.course_stats` | `course_code` VARCHAR(10), `semester` CHAR(6), `enrollment_count` INT; PK(`course_code`,`semester`) |
| `lms_db.class_members` | `student_id` VARCHAR(10), `course_code` VARCHAR(10), `semester` CHAR(6), `joined_at` DATETIME(3); PK(`student_id`,`course_code`,`semester`) |

`tuition_charges.event_id` cố ý **không UNIQUE**, để việc chống trùng do `processed_events` đảm nhiệm và kiểm chứng được.

## 6. Trạng thái nhận tin

| `status` | Ý nghĩa | Hành động với broker |
|---|---|---|
| `received` | Đã nhận, chưa xong | chưa có |
| `success` | Nghiệp vụ đã commit | ack |
| `duplicate` | `event_id` đã xử lý | ack |
| `retry` | Lỗi tạm thời | reject, requeue |
| `rejected` | Lỗi không khắc phục được | reject, không requeue |

Mỗi lần giao tạo một dòng `delivery_log`: chèn `received` và commit ngay, sau đó cập nhật dòng đó. Dòng còn `received` nghĩa là worker chết giữa chừng.

## 7. Log stdout

Mỗi dòng là một JSON:

```json
{"ts":"2026-11-29T14:00:00.123Z","event_id":"...","service":"finance","worker_id":"finance-worker-1","queue":"s1.finance.work","redelivered":false,"delivery_count":0,"status":"success","error":null}
```

Lỗi không xác định in thêm traceback nhiều dòng ra stdout ngay trước dòng JSON `retry`. Công cụ đọc log chỉ xử lý các dòng bắt đầu bằng `{`.

## 8. Module dùng chung

| Module | Giao diện | Task |
|---|---|---|
| `common/config.py` | `load_settings() -> Settings` | T03 |
| `common/logging.py` | `log_event(**fields) -> None` | T03 |
| `common/events.py` | `build_event(data: dict) -> dict`, `parse_event(body: bytes) -> dict`, `InvalidEvent` | T03 |
| `common/rabbit.py` | `connect(settings, attempts=30)`, `declare_events_exchange(channel)`, `declare_consumer_queue(channel, queue, dlq, binding_key=None)` | T03 |
| `common/db.py` | `connect_db(settings)` | T03 |
| `common/errors.py` | `TransientError`, `PermanentError` | T03 |
| `common/faults.py` | gây lỗi theo `FAULT_MODE` | T10, mở rộng ở T11 |
| `common/metrics.py` | `record_delivery(service, status, elapsed_seconds) -> None`, `start_metrics_server(port) -> None` | T14 |
| `common/consumer.py` | `run_consumer(settings, service, queue, dlq, handler, binding_key=None)` | T03, mở rộng ở T10, T11, T14 |

`handler(cursor, event: dict) -> None` chạy trong transaction do `run_consumer` quản lý. Handler không tự commit, không ack.

`common/` không chứa tên queue của service nào.

## 9. Biến môi trường

| Biến | Dùng bởi | Mặc định |
|---|---|---|
| `MODE` | Compose, gán vào `PUBLISH_MODE` và `CONSUME_MODE` | `pubsub` |
| `OUTBOX_ENABLED` | Academic API và relay, nhận `true` hoặc `false` | `false` |
| `RABBITMQ_HOST`, `RABBITMQ_PORT` | tất cả | `rabbitmq`, `5672` |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | tất cả | bắt buộc |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | service có DB | `mysql`, `3306` |
| `WORKER_ID` | consumer | tên service trong Compose |
| `PROCESSING_DELAY_MS` | consumer | `0` |
| `WORKER3_DELAY_MS` | Compose, ghi đè độ trễ của `finance-worker-3` (T06) | rỗng |
| `GRAFANA_PASSWORD` | Grafana (T13) | bắt buộc khi bật `monitoring` |
| `TUITION_PER_CREDIT` | finance | `500000` |
| `SMTP_HOST`, `SMTP_PORT` | notification | `mailpit`, `1025` |
| `METRICS_PORT` | consumer | `9100` |
| `FAULT_MODE` | consumer | `none` |
| `FAULT_COURSE_CODE` | consumer | rỗng |
| `FAULT_FAIL_TIMES` | consumer | `2` |

`FAULT_MODE` chỉ tác động lên event có `course_code` bằng `FAULT_COURSE_CODE`:

| Giá trị | Hành vi |
|---|---|
| `none` | không gây lỗi |
| `crash_after_commit` | lần giao đầu: commit xong thì `os._exit(1)` trước khi ack |
| `fail_times` | ném `TransientError` khi `delivery_count < FAULT_FAIL_TIMES` |
| `fail_always` | luôn ném `TransientError` |

Khi test lỗi chỉ bật `FAULT_MODE` cho **một service**.

## 10. Compose profile

| Profile | Service |
|---|---|
| (mặc định) | `rabbitmq`, `mysql`, `mailpit` |
| `core` | `academic`, `academic-relay`, `finance-worker-1`, `finance-worker-2`, `finance-worker-3` |
| `pubsub` | `notification`, `analytics` |
| `lms` | `lms` |
| `monitoring` | `prometheus`, `grafana` |

```bash
MODE=work_queue docker compose --profile core up -d --build
MODE=pubsub docker compose --profile core --profile pubsub up -d --build
MODE=pubsub docker compose --profile lms up -d --build --no-deps lms
```

```bash
docker compose --profile monitoring up -d
```

Prometheus ở `http://localhost:9090`, Grafana ở `http://localhost:3001` (user `admin`, mật khẩu là `GRAFANA_PASSWORD`). Prometheus lấy số liệu RabbitMQ từ `rabbitmq:15692`, cổng này không mở ra máy host. Dashboard `Topic 07 - RabbitMQ queues` và datasource `prometheus` được provision tự động từ `monitoring/grafana`. Tắt profile `monitoring` thì luồng chính không bị ảnh hưởng. Nếu rabbitmq hoặc prometheus báo `eacces` / `permission denied` khi đọc file mount thì chạy `chmod -R a+rX monitoring infra`.

Mỗi consumer mở `METRICS_PORT` (mặc định `9100`, không mở ra máy host) và Prometheus lấy số liệu qua job `workers`. `events_processed_total{service, status}` tăng đúng một lần cho mỗi lần giao, với `status` là `success`, `duplicate`, `retry` hoặc `rejected`. `event_processing_seconds{service}` đo từ lúc nhận đến trước ack hoặc reject. Không có label `event_id`. Counter về 0 khi worker khởi động lại, nên Grafana không dùng để đối chiếu chính xác số event.

Đổi kịch bản: `make down` trước, reset dữ liệu rồi khởi động lại.

Consumer dùng `restart: "no"` để việc kill worker khi test không bị Compose tự bật lại.

`academic-relay` chạy một instance từ cùng image với `academic`. Khi `OUTBOX_ENABLED=false` nó vẫn giữ container chạy và không gửi gì, để `docker compose up --wait` không coi nó là đã thoát.
