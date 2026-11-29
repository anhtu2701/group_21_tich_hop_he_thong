# T08. Analytics Service

| | |
|---|---|
| Jira | [THHT-14](https://tuahptit.atlassian.net/browse/THHT-14) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T02](T02-ha-tang.md) (THHT-8), [T03](T03-module-chung.md) (THHT-9), [T04](T04-database.md) (THHT-10) |
| Đang chặn | [T09](T09-them-lms.md) (THHT-15), [T11](T11-retry-dlq.md) (THHT-17) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-14-analytics`.

## Mục tiêu

Analytics nhận bản sao riêng và đếm lượt đăng ký theo học phần, học kỳ.

## File tạo hoặc sửa

```text
analytics/__init__.py
analytics/worker.py
analytics/handler.py
docker-compose.yml
```

## Các bước

1. `worker.py`: queue `analytics.enrolled.q`, DLQ `analytics.enrolled.dlq`, binding `student.enrolled`.
2. `handler.py`: upsert bằng cursor được truyền vào.
   ```sql
   INSERT INTO course_stats (course_code, semester, enrollment_count)
   VALUES (%s, %s, 1)
   ON DUPLICATE KEY UPDATE enrollment_count = enrollment_count + 1
   ```
3. Compose: service `analytics`, profile `pubsub`, `DB_NAME: analytics_db`, `restart: "no"`.

Phép cộng dồn **không tự idempotent**: giao lại sẽ đếm thừa nếu chưa có T10. Sau khi T10 merge phải kiểm tra lại trường hợp này.

## Kiểm tra

```bash
MODE=pubsub docker compose --profile core --profile pubsub up -d --build
```

Gửi 10 đăng ký khác nhau rồi đối chiếu:

```sql
SELECT SUM(enrollment_count) FROM analytics_db.course_stats;
SELECT COUNT(DISTINCT event_id) FROM analytics_db.delivery_log WHERE status = 'success';
```

Bắt đầu từ bảng trống thì cả hai bằng 10.

## Tiêu chí hoàn thành

- [ ] Nhận đủ sự kiện theo đăng ký
- [ ] Số liệu thống kê khớp số sự kiện đã publish trong điều kiện bình thường
- [ ] Log có `event_id`

## Lỗi thường gặp

- Đọc trực tiếp `academic_db` để đếm. Analytics chỉ dùng dữ liệu trong sự kiện.
- Đọc giá trị rồi cộng trong Python, gây sai khi có nhiều consumer.
