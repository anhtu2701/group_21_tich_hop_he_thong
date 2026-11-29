# T11. Retry có giới hạn và DLQ

| | |
|---|---|
| Jira | [THHT-17](https://tuahptit.atlassian.net/browse/THHT-17) |
| Ước lượng | 5 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T06](T06-finance-worker.md) (THHT-12), [T07](T07-notification.md) (THHT-13), [T08](T08-analytics.md) (THHT-14) |
| Đang chặn | [T17](T17-test-loi.md) (THHT-23) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-17-retry-dlq`.

## Mục tiêu

Retry có giới hạn, phân biệt lỗi tạm thời và lỗi vĩnh viễn, có DLQ và cách xử lý tiếp.

## File tạo hoặc sửa

```text
common/consumer.py
common/faults.py
scripts/dlq.py
docs/dlq-runbook.md
docs/contracts.md        (nếu hành vi thực tế khác tài liệu)
```

## Các bước

1. Argument queue đã được khai báo từ T03. Xác nhận trên broker bằng `rabbitmqctl list_queues name arguments`.
2. Phân loại lỗi trong `consumer.py`:

| Ngoại lệ | `status` | Hành động |
|---|---|---|
| `InvalidEvent`, `PermanentError` | `rejected` | `basic_reject(requeue=False)` |
| `TransientError`, lỗi DB, lỗi kết nối | `retry` | `basic_reject(requeue=True)` |
| Lỗi không xác định | `retry` kèm traceback ở stdout | `basic_reject(requeue=True)` |

   Không dùng `basic_nack(requeue=True)` trong đường xử lý lỗi.
3. `faults.py`: thêm `fault_before_handler(settings, event, delivery_count)` cho `fail_times` và `fail_always` theo mục 9 của hợp đồng. Dùng `delivery_count` từ header nên đúng cả khi worker khác nhận lại.
4. `scripts/dlq.py`:

| Lệnh | Hành vi |
|---|---|
| `list --dlq <tên>` | In `message_id`, header `x-death`, body; trả message lại DLQ |
| `replay --dlq <tên> --queue <queue gốc> --limit N` | Publish về **đúng queue gốc** qua default exchange, có confirm và `mandatory`, xong mới ack bản trong DLQ |
| `purge --dlq <tên> --yes` | Xóa, bắt buộc có `--yes` |

   - Replay không gửi qua `academic.events`, nếu không mọi subscriber đều nhận lại.
   - Giữ nguyên body và `message_id`.
   - `list`: lấy các message bằng `basic_get` không ack rồi `basic_nack(multiple=True, requeue=True)`. DLQ là quorum queue có giới hạn mặc định 20; trả lại bằng đóng channel hoặc `reject` có thể làm tăng delivery-count và mất message sau nhiều lần xem. Đây là ngoại lệ duy nhất dùng `nack`, được phép comment lý do. Phải kiểm chứng bằng cách chạy `list` hơn 20 lần.
5. `docs/dlq-runbook.md`: cách phát hiện, xem nguyên nhân, sửa, replay hoặc bỏ.

## Kiểm chứng hành vi broker

Chạy `FAULT_MODE=fail_always` cho một mã học phần, ghi lại:

```sql
SELECT delivery_count, status, worker_id, received_at FROM finance_db.delivery_log WHERE event_id = '<id>' ORDER BY id;
```

| Kiểm tra | Kỳ vọng theo tài liệu |
|---|---|
| Số lần giao | 4, `delivery_count` 0 đến 3 |
| Khoảng cách | tăng dần, khoảng 2s, 4s, 6s |
| Sau lần cuối | message nằm trong đúng DLQ |

Đây là kỳ vọng, chưa phải kết quả đã kiểm chứng. Nếu khác thì ghi số thực tế, tìm lý do và sửa `docs/contracts.md`.

`fail_times` với `FAULT_FAIL_TIMES=2`: 2 dòng `retry` rồi 1 `success`.

Nếu phải đổi argument của queue: dừng consumer, xóa queue, khởi động lại.

## Lưu ý về DLQ

Dead-letter của quorum queue mặc định là at-most-once. Demo một node giữ mặc định; ghi vào phần hạn chế của báo cáo.

Khi DB ngừng lâu hơn tổng thời gian retry, message sẽ vào DLQ. Xử lý bằng replay, và ghi nhận giới hạn này.

## Tiêu chí hoàn thành

- [ ] Lỗi tạm thời phục hồi sau khi thử lại
- [ ] Lỗi kéo dài vào đúng DLQ sau khi hết giới hạn
- [ ] Message sai dữ liệu vào DLQ ngay
- [ ] Lỗi của một service không ảnh hưởng queue của service khác
- [ ] `scripts/dlq.py` list và replay chạy được; xem nhiều lần không mất message

## Lỗi thường gặp

- Đặt DLX kiểu topic và giữ routing key gốc: message lỗi đi lạc hoặc vào nhiều DLQ.
- Ack message DLQ trước khi publish lại được confirm.
- Bật `FAULT_MODE` cho nhiều service cùng lúc khiến log khó đọc.
