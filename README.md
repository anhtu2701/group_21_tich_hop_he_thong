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
