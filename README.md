# Chủ đề 07: Message Queue và Publish/Subscribe

Bài tập lớn học phần Nhập môn Tích hợp hệ thống. Academic nhận đăng ký học phần và phát sự kiện `student.enrolled` qua RabbitMQ.

## 1. Giới thiệu

```text
POST /enrollments
      |
  academic ──> exchange academic.events ──┬─> finance.enrolled.q      ─> 3 Finance Worker  (tính học phí)
      |        (routing student.enrolled) ├─> notification.enrolled.q ─> notification      (gửi mail vào Mailpit)
  academic_db                             ├─> analytics.enrolled.q    ─> analytics         (đếm lượt đăng ký)
                                          └─> lms.enrolled.q          ─> lms               (thêm sau)
```

- **Kịch bản (i), `MODE=work_queue`:** một queue `s1.finance.work`, ba Finance Worker chia tải.
- **Kịch bản (ii), `MODE=pubsub`:** mỗi service một queue và nhận một bản sao.
- Giao nhận là **at-least-once**, consumer idempotent theo `event_id`. Hết số lần thử lại thì message vào DLQ.

Chi tiết: [thiết kế](docs/design.md), [hợp đồng chung](docs/contracts.md).

## 2. Yêu cầu môi trường

| Công cụ | Phiên bản đã kiểm chứng |
|---|---|
| Docker Engine | 29.8.0 |
| Docker Compose | 5.5.1 (cần Compose v2 trở lên) |
| Python (chạy script trên máy host) | 3.12.3 |
| GNU Make | 4.3 |
| RabbitMQ (image `rabbitmq:4.4-management`) | 4.4.1 |
| Hệ điều hành | Ubuntu 24.04 |

Các cổng cần trống trên `127.0.0.1`: `8000`, `5672`, `15672`, `3307`, `8025`, `1025`, `9090`, `3001`.

## 3. Cài đặt

```bash
git clone https://github.com/anhtu2701/group_21_tich_hop_he_thong.git
cd group_21_tich_hop_he_thong
make env
```

Mở `.env` và đổi các mật khẩu `change_me_*` **trước lần chạy đầu**. Dùng chữ và số, không có dấu cách hay dấu nháy. Sau đó:

```bash
make up
make venv
```

`make up` chạy hạ tầng (RabbitMQ, MySQL, Mailpit). `make venv` tạo `.venv` cho các script.

**Windows PowerShell** (không cần `make`): thay `make env` bằng `Copy-Item .env.example .env`, `make up` bằng `docker compose up -d --wait rabbitmq mysql mailpit`, `make venv` bằng `py -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt`. Thay `.venv/bin/python` bằng `.\.venv\Scripts\python.exe`, và đặt biến bằng `$env:MODE = "pubsub"` thay cho tiền tố `MODE=pubsub`. Các lệnh PowerShell chưa được kiểm chứng trong lần chạy máy sạch.

## 4. Kịch bản (i): Work Queue

```bash
MODE=work_queue PROCESSING_DELAY_MS=200 docker compose --profile core up -d --build --wait
.venv/bin/python -m scripts.reset --yes
.venv/bin/python -m scripts.load --count 100 --semester 2026-1 --output artifacts/s1.json
.venv/bin/python -m scripts.verify --run artifacts/s1.json --scenario s1 --expect-clean
```

Kết quả mong đợi: `RESULT: PASS`, `success=100/100`, dòng `workers:` có cả ba worker. Trong Management UI, queue `s1.finance.work` có 3 consumer.

Gọi API bằng tay (sau khi `reset`, để không trùng đăng ký):

```bash
curl -X POST http://localhost:8000/enrollments -H 'Content-Type: application/json' -d '{"student_id":"SV001","course_code":"INT0001","semester":"2026-2"}'
```

## 5. Kịch bản (ii): Publish/Subscribe

Đổi kịch bản thì xóa sạch trước, để queue và binding cũ không nhận tiếp message:

```bash
make reset
make up
MODE=pubsub docker compose --profile core --profile pubsub up -d --build --wait
.venv/bin/python -m scripts.load --count 20 --semester 2026-1 --output artifacts/s2.json
.venv/bin/python -m scripts.verify --run artifacts/s2.json --scenario s2 --services finance,notification,analytics --expect-clean
```

Kết quả mong đợi: mỗi service `success=20/20`; Mailpit có 20 thư. Ba Finance Worker vẫn chia tải trong queue của Finance.

## 6. Thêm subscriber LMS

Chạy tiếp từ kịch bản (ii), không dừng service nào:

```bash
docker inspect -f '{{.State.StartedAt}} {{.Image}}' $(docker compose ps -q academic)
MODE=pubsub docker compose --profile lms up -d --build --wait --no-deps lms
docker inspect -f '{{.State.StartedAt}} {{.Image}}' $(docker compose ps -q academic)
.venv/bin/python -m scripts.load --count 10 --semester 2026-2 --output artifacts/lms.json
.venv/bin/python -m scripts.verify --run artifacts/lms.json --scenario s2 --services finance,notification,analytics,lms --expect-clean
```

Kết quả mong đợi: hai dòng `docker inspect` giống nhau (publisher không khởi động lại); bốn service `success=10/10`. LMS không nhận các sự kiện phát trước khi queue của nó tồn tại.

## 7. Tạo tải và đối chiếu

Các script chạy trên máy host và tự đọc `.env` (mặc định `localhost:3307` cho MySQL, `localhost:5672` cho RabbitMQ).

| Lệnh | Việc làm |
|---|---|
| `scripts.load --count N --semester YYYY-N [--course CODE] --output FILE` | Gửi N đăng ký qua API, ghi lại `event_id` |
| `scripts.verify --run FILE --scenario s1\|s2 [--services ...] [--expect-clean]` | Đối chiếu `event_id` với database từng service |
| `scripts.reset --yes` | Xóa dữ liệu giao dịch và message trong queue, giữ sinh viên và học phần |

`verify` chỉ kết luận khi queue chính không còn message chờ giao và kết quả không đổi trong 3 giây. Mã thoát: `0` PASS, `1` FAIL, `2` không đối chiếu được. `--expect-clean` yêu cầu không có lần giao lại, retry hay rejected.

Gửi lại cùng bộ đăng ký trong một học kỳ sẽ bị từ chối (HTTP 409): chạy `reset` hoặc đổi `--semester`.

## 8. Kiểm thử lỗi và DLQ

- [docs/fault-tests.md](docs/fault-tests.md): lệnh chạy lại TC4 đến TC10 và cách khôi phục.
- [docs/dlq-runbook.md](docs/dlq-runbook.md): xem, replay và xóa message trong DLQ.
- Minh chứng đã chạy: `docs/evidence/`.

Consumer tự kết nối lại khi RabbitMQ khởi động lại hoặc dừng một lúc. Consumer dùng `restart: "no"`, nên worker bị `kill` (hoặc chết do `FAULT_MODE=crash_after_commit`) phải bật lại bằng `docker compose start <service>`.

**Outbox** (tùy chọn): đặt `OUTBOX_ENABLED=true` khi khởi động profile `core` thì API ghi sự kiện cùng transaction với đăng ký và `academic-relay` gửi lại khi broker lỗi.

## 9. Giao diện quản trị

| Dịch vụ | Địa chỉ | Đăng nhập |
|---|---|---|
| Academic API | http://localhost:8000/docs | không |
| RabbitMQ Management | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` |
| Mailpit | http://localhost:8025 | không |
| Prometheus | http://localhost:9090 | không |
| Grafana | http://localhost:3001 | `admin` / `GRAFANA_PASSWORD` |
| MySQL | `localhost:3307` | các user trong `.env` |

Prometheus và Grafana thuộc profile `monitoring`:

```bash
docker compose --profile monitoring up -d
```

Dashboard `Topic 07 - RabbitMQ queues` được nạp sẵn.

## 10. Dọn dẹp và reset

| Lệnh | Tác dụng |
|---|---|
| `.venv/bin/python -m scripts.reset --yes` | Xóa dữ liệu thử, giữ container |
| `make down` | Dừng và xóa container, **giữ** dữ liệu |
| `make reset` | Xóa cả volume: mất toàn bộ dữ liệu |

`make ps` xem trạng thái, `make logs` xem log.

## 11. Lỗi thường gặp

| Triệu chứng | Cách xử lý |
|---|---|
| `port is already allocated` | Tắt chương trình đang giữ cổng, hoặc đổi cổng như ví dụ bên dưới |
| RabbitMQ hoặc Prometheus báo `eacces` / `permission denied` khi đọc file mount | `chmod -R a+rX monitoring infra` |
| `Access denied` từ MySQL sau khi đổi mật khẩu trong `.env` | Mật khẩu chỉ được nạp khi tạo volume: `make reset` rồi chạy lại |
| Grafana không nhận `GRAFANA_PASSWORD` mới | Như trên, mật khẩu nằm trong volume `grafana_data` |
| `missing required environment variable` | Chạy lệnh từ thư mục gốc repo và kiểm tra có `.env` |
| `verify` báo `queue_not_drained` | Consumer của queue đó đang dừng: `make ps` |
| Số liệu `rabbitmqctl list_queues` chưa đổi | Số liệu cập nhật trễ vài giây, đọc lại sau khoảng 10 giây |
| `up --wait` lỗi ở lần đầu trên volume mới | Chạy lại lệnh `up` |

Đổi cổng API khi `8000` đã bị chiếm: tạo `docker-compose.override.yml`

```yaml
services:
  academic:
    ports: !override
      - "127.0.0.1:8010:8000"
```

rồi đặt `export ACADEMIC_BASE_URL=http://localhost:8010` cho `scripts.load`. Không commit file này.

## Cấu trúc

```text
common/          module dùng chung
academic/        API, publisher và outbox relay
finance/         consumer tính học phí
notification/    consumer gửi mail giả
analytics/       consumer thống kê
lms/             subscriber thêm sau
scripts/         tạo tải, đối chiếu, DLQ, gửi message lỗi
infra/           Dockerfile, SQL khởi tạo, cấu hình RabbitMQ
monitoring/      Prometheus và Grafana
docs/            thiết kế, hợp đồng, runbook, minh chứng
plans/           kế hoạch chi tiết từng task Jira
```

## Làm việc trong repo

1. Đọc `AGENTS.md`.
2. Đọc `docs/design.md` và `docs/contracts.md`.
3. Mở `plans/README.md`, chọn task không còn bị chặn.

Jira: https://tuahptit.atlassian.net/jira/software/projects/THHT/boards/3
