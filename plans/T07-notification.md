# T07. Notification Service

| | |
|---|---|
| Jira | [THHT-13](https://tuahptit.atlassian.net/browse/THHT-13) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T02](T02-ha-tang.md) (THHT-8), [T03](T03-module-chung.md) (THHT-9), [T04](T04-database.md) (THHT-10) |
| Đang chặn | [T09](T09-them-lms.md) (THHT-15), [T11](T11-retry-dlq.md) (THHT-17) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-13-notification`.

## Mục tiêu

Notification nhận bản sao riêng của sự kiện và gửi mail xác nhận qua Mailpit.

## File tạo hoặc sửa

```text
notification/__init__.py
notification/worker.py
notification/handler.py
notification/mailer.py
tests/test_notification.py
docker-compose.yml
```

## Các bước

1. `worker.py`: `run_consumer(settings, "notification", "notification.enrolled.q", "notification.enrolled.dlq", handler, "student.enrolled")`. Tên queue khai báo trong thư mục này.
2. `mailer.py`: dùng `smtplib` và `email.message.EmailMessage`, host `SMTP_HOST`, port `SMTP_PORT`, có timeout.
   - Tiêu đề: `Xác nhận đăng ký học phần <course_code>`.
   - Nội dung: tên sinh viên, mã học phần, số tín chỉ, học kỳ, `event_id`.
   - Không ghi là đã thanh toán (BR-12).
3. `handler.py`: gửi mail, rồi chèn `sent_notifications` bằng cursor. Lỗi SMTP thì ném `TransientError`.
4. Compose: service `notification`, profile `pubsub`, `DB_NAME: notification_db`, `restart: "no"`.
5. Test nội dung mail (không cần SMTP thật).

## Giới hạn phải ghi nhận

Gửi mail **không nằm trong transaction DB**. Nếu worker chết sau khi gửi mail và trước khi commit, lần giao lại sẽ gửi mail lần nữa. Idempotency ở T10 chặn được giao lại sau commit, không chặn được khoảng hở này. Ghi vào báo cáo, không che giấu.

## Kiểm tra

```bash
MODE=pubsub docker compose --profile core --profile pubsub up -d --build
curl -s http://localhost:8025/api/v1/messages
```

- Gửi 1 đăng ký: Mailpit có 1 mail đến đúng địa chỉ `@example.test`.
- `docker compose stop finance-worker-1 finance-worker-2 finance-worker-3`: Notification vẫn nhận và gửi bình thường. Bật lại sau khi thử.
- `docker compose stop mailpit`, gửi 1 đăng ký: log `retry`. Bật Mailpit lại ngay hoặc kiểm tra DLQ sau khi hết lượt.

## Tiêu chí hoàn thành

- [ ] Publish một sự kiện thì thấy email trên Mailpit
- [ ] Service nhận đủ sự kiện theo đăng ký, không phụ thuộc Finance hay Analytics
- [ ] Log có `event_id`

## Lỗi thường gặp

- Dùng chung queue với Finance: hai service sẽ tranh message của nhau.
- Bắt lỗi SMTP rồi bỏ qua, làm message bị ack dù chưa gửi.
- Cấu hình SMTP ra server thật. Chỉ dùng Mailpit.
