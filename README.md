# Chủ đề 07: Message Queue và Publish/Subscribe

Bài tập lớn học phần Nhập môn Tích hợp hệ thống. Academic phát sự kiện `student.enrolled`.

> Trạng thái: khung repo. Mới có hạ tầng nền; các service được làm theo `plans/`. README hoàn chỉnh thuộc task T18.

## Yêu cầu

- Docker Engine và Docker Compose v2
- Python 3.12 trở lên (cho script chạy ngoài container)
- `make`

## Chạy hạ tầng

```bash
make up
make ps
```

`make up` tạo `.env` từ `.env.example` nếu chưa có. Đổi mật khẩu trong `.env` trước lần chạy đầu.

| Dịch vụ | Địa chỉ |
|---|---|
| RabbitMQ Management | http://localhost:15672 |
| RabbitMQ AMQP | localhost:5672 |
| MySQL | localhost:3307 |
| Mailpit | http://localhost:8025 |

Dừng: `make down`. Xóa cả dữ liệu: `make reset`.

## Tạo tải, đối chiếu và reset dữ liệu

Các script chạy trên máy host và tự đọc cấu hình từ `.env` (mặc định kết nối `localhost:3307` cho MySQL và `localhost:5672` cho RabbitMQ khi biến môi trường chưa được ghi đè):

```bash
make venv
.venv/bin/python -m scripts.reset --yes
.venv/bin/python -m scripts.load --count 100 --semester 2026-1
.venv/bin/python -m scripts.verify --run artifacts/run-<timestamp>.json --scenario s1 --expect-clean
.venv/bin/python -m scripts.verify --run artifacts/run-<timestamp>.json --scenario s2 --services finance,notification,analytics
```

Trên Windows PowerShell, thay `.venv/bin/python` bằng `.\.venv\Scripts\python.exe` (tạo `.venv` bằng `py -m venv .venv`). Nên dừng consumer trước khi chạy `scripts.reset --yes`.

`scripts.verify` chỉ kết luận khi queue chính của từng service đã không còn message chờ giao (đọc trực tiếp từ broker) và kết quả không đổi trong 3 giây. Mã thoát: `0` PASS, `1` FAIL, `2` không đối chiếu được.

## Cấu trúc

```text
common/          module dùng chung
academic/        API và publisher
finance/         consumer tính học phí
notification/    consumer gửi mail giả
analytics/       consumer thống kê
lms/             subscriber thêm sau
scripts/         tạo tải, đối chiếu, gây lỗi
infra/           cấu hình hạ tầng
monitoring/      Prometheus và Grafana
docs/            thiết kế, hợp đồng, báo cáo, minh chứng
plans/           kế hoạch chi tiết từng task Jira
```

## Bắt đầu làm việc

1. Đọc `AGENTS.md`.
2. Đọc `docs/design.md` để nắm kiến trúc và luồng chạy.
3. Đọc `docs/contracts.md`.
4. Mở `plans/README.md`, chọn task không còn bị chặn.

Jira: https://tuahptit.atlassian.net/jira/software/projects/THHT/boards/3
