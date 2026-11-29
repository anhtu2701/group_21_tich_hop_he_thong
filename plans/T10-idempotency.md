# T10. Idempotency cho consumer

| | |
|---|---|
| Jira | [THHT-16](https://tuahptit.atlassian.net/browse/THHT-16) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T06](T06-finance-worker.md) (THHT-12) |
| Đang chặn | [T17](T17-test-loi.md) (THHT-23) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-16-idempotency`.

## Mục tiêu

Message giao lại không tạo kết quả nghiệp vụ trùng. Cơ chế: **at-least-once + consumer idempotent**.

## File tạo hoặc sửa

```text
common/consumer.py
common/idempotency.py
common/faults.py
tests/test_idempotency.py
```

## Các bước

1. `idempotency.py`: `claim_event(cursor, consumer_name, event_id) -> bool`. Chèn `processed_events`; bắt `pymysql.err.IntegrityError` mã 1062 thì trả `False`. Lỗi khác ném tiếp.
2. Sửa bước xử lý trong `consumer.py`, tất cả trong **một transaction**:

| Thứ tự | Hành động |
|---|---|
| 1 | Bắt đầu transaction |
| 2 | `claim_event`. `False`: rollback, cập nhật log `duplicate`, ack, kết thúc |
| 3 | `handler(cursor, event)` |
| 4 | Cập nhật log `success` |
| 5 | Commit |
| 6 | `fault_after_commit(...)` |
| 7 | Ack |

   Handler lỗi thì rollback cả bản ghi chống trùng, để lần sau xử lý lại được.
3. `faults.py`: `fault_after_commit(settings, event, redelivered)`. Khi `FAULT_MODE=crash_after_commit`, `course_code` khớp `FAULT_COURSE_CODE` và không phải giao lại thì gọi `os._exit(1)`. Đây là chỗ cố tình gây lỗi, được phép có một comment ngắn nêu lý do.
4. Vì logic nằm trong `common`, mọi consumer tự được áp dụng. `consumer_name` là tên service.

## Kiểm tra

1. Gửi một đăng ký, lấy `payload` trong `academic_db.published_events`, publish lại nguyên body vào queue của Finance qua default exchange (Management UI).
   - `delivery_log`: 1 `success`, 1 `duplicate`.
   - `tuition_charges`: đúng 1 dòng cho `event_id` đó.
2. Crash sau commit:
   ```bash
   FAULT_MODE=crash_after_commit FAULT_COURSE_CODE=INT0010 MODE=work_queue docker compose --profile core up -d --force-recreate --no-deps finance-worker-1 finance-worker-2 finance-worker-3
   ```
   Gửi 1 đăng ký `INT0010`. Một worker thoát; worker khác nhận lại sau độ trễ retry và ghi `duplicate`. Vẫn chỉ 1 khoản phí. Khôi phục bằng cách tạo lại 3 worker không có `FAULT_*`.
3. Handler ném lỗi sau `claim_event`: lần giao lại vẫn xử lý được, không bị coi là trùng.
4. Nếu T08 đã merge: lặp bước 1 với Analytics, số đếm không tăng thêm.

## Tiêu chí hoàn thành

- [ ] Gửi lại cùng một `event_id` không tạo thêm khoản học phí
- [ ] Crash sau commit: message được giao lại và nhận diện là trùng
- [ ] Handler lỗi không để lại bản ghi trong `processed_events`
- [ ] Mô tả đúng là at-least-once + idempotent

## Lỗi thường gặp

- Kiểm tra bằng `SELECT` rồi mới `INSERT`: hai worker có thể cùng lọt qua.
- Commit `processed_events` tách khỏi nghiệp vụ: lỗi giữa chừng làm mất việc.
- Dùng `worker_id` làm `consumer_name`: worker khác sẽ xử lý lại.
