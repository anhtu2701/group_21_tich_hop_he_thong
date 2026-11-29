# T12. (Tùy chọn) Transactional Outbox

| | |
|---|---|
| Jira | [THHT-18](https://tuahptit.atlassian.net/browse/THHT-18) |
| Ước lượng | 3 SP |
| Ưu tiên | Low |
| Bị chặn bởi | [T05](T05-academic-publisher.md) (THHT-11) |
| Đang chặn | không |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-18-outbox`.

## Mục tiêu

**Tùy chọn.** Đăng ký đã lưu thì sự kiện chắc chắn sẽ được gửi khi broker hoạt động lại. Chỉ làm khi phần bắt buộc đã xong.

## File tạo hoặc sửa

```text
academic/outbox_relay.py
academic/repository.py
academic/service.py
academic/main.py
infra/mysql/init/02-schema.sql
scripts/reset.py
docker-compose.yml
.env.example
docs/contracts.md
AGENTS.md              (BR-08)
docs/evidence/TC11/
```

## Thiết kế

1. Thêm bảng `outbox` trong `academic_db`:

| Cột | Kiểu |
|---|---|
| `id` | BIGINT AUTO_INCREMENT PK |
| `event_id` | CHAR(36) UNIQUE |
| `payload` | JSON |
| `created_at` | DATETIME(3) |
| `sent_at` | DATETIME(3) NULL |
| `last_error` | TEXT NULL |

   Sửa schema phải `make reset`. Bổ sung bảng này vào `reset.py` nếu T15 đã xong.
2. Thêm biến `OUTBOX_ENABLED`, mặc định `false` để hành vi cũ không đổi.
3. Khi bật: một transaction ghi `enrollments`, `published_events` (`pending`) và `outbox`. Commit xong trả 201, không publish trong request.
4. Relay là service riêng `academic-relay`, profile `core`, dùng cùng image, **chỉ một instance**. Khi `OUTBOX_ENABLED=false` relay không gửi gì.
   - Mỗi 1 giây đọc các dòng `sent_at IS NULL` theo `id`, tối đa 50 dòng.
   - Publish bằng `publisher.publish` với `payload` đã lưu.
   - Có confirm thì ghi `sent_at` và đổi `published_events` thành `published`.
   - Lỗi thì giữ `sent_at` rỗng, ghi `last_error`, lần sau thử lại.
5. Relay chết sau khi publish và trước khi cập nhật sẽ gửi trùng với cùng `event_id`. Consumer xử lý nhờ T10.
6. Cập nhật BR-08 và các mục 4, 5, 9, 10 của hợp đồng.

Dòng đã `failed` từ chế độ cũ không tự gửi lại.

## Kiểm tra TC11

1. Bật outbox, khởi động consumer một lần để có queue.
2. `docker compose stop rabbitmq`
3. Gửi 5 đăng ký: nhận 201, 5 dòng `outbox` có `sent_at` rỗng.
4. `docker compose start rabbitmq`
5. 5 dòng có `sent_at`, `published_events` chuyển `published`, consumer xử lý đủ 5 `event_id`.

## Tiêu chí hoàn thành

- [ ] Broker tắt vẫn đăng ký được và sự kiện nằm trong outbox
- [ ] Broker sống lại thì sự kiện được gửi bù
- [ ] Tắt `OUTBOX_ENABLED` thì TC1–TC3 vẫn như cũ
- [ ] Có log và ảnh minh chứng TC11

## Lỗi thường gặp

- Chạy nhiều relay mà không khóa dòng: gửi trùng liên tục.
- Sinh `event_id` mới khi gửi lại.
- Đánh dấu `published` trước khi có confirm.
