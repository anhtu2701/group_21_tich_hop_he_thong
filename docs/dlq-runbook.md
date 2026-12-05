# Xử lý Dead Letter Queue

DLQ nhận message mà consumer từ chối vĩnh viễn, hoặc message đã hết số lần giao của quorum queue (`x-delivery-limit=3`, tức 4 lần giao). Mỗi queue chính có một DLQ riêng, bind vào `academic.dlx` bằng routing key đúng tên queue chính.

| Queue chính | DLQ |
|---|---|
| `s1.finance.work` | `s1.finance.work.dlq` |
| `finance.enrolled.q` | `finance.enrolled.dlq` |
| `notification.enrolled.q` | `notification.enrolled.dlq` |
| `analytics.enrolled.q` | `analytics.enrolled.dlq` |
| `lms.enrolled.q` | `lms.enrolled.dlq` |

Chạy lệnh từ thư mục gốc repo sau khi `make venv`. Script tự đọc `.env`; `RABBITMQ_HOST` mặc định là `localhost`, biến môi trường đã đặt được ưu tiên hơn `.env`.

## Phát hiện

1. RabbitMQ Management UI, tab Queues: DLQ có `Ready > 0`. Không dùng Get messages của UI để xem đi xem lại; thao tác đó có thể làm tăng delivery-count của quorum queue.
2. Liệt kê mà không lấy mất message:

```bash
.venv/bin/python -m scripts.dlq list --dlq finance.enrolled.dlq
```

Lệnh in `message_id`, header `x-death` và `body`, rồi trả toàn bộ message lại DLQ.

3. `delivery_log` của đúng service. `message_id` trên broker bằng `event_id`.

```sql
SELECT delivery_count, status, worker_id, error, received_at
FROM finance_db.delivery_log
WHERE event_id = '7f0c6d1e-2b8a-4d1f-9c57-0a4f6d2b1e33'
ORDER BY id;
```

Đổi database theo service (`notification_db`, `analytics_db`, `lms_db`). Một dòng `rejected` là lỗi không khắc phục được. Nhiều dòng `retry` với `delivery_count` tăng dần rồi message biến khỏi queue chính là hết hạn retry.

## Đọc nguyên nhân

`x-death` là một mảng. Phần tử đầu cho lần chết gần nhất:

| Trường | Cách đọc |
|---|---|
| `reason` | `rejected`: consumer gọi `basic_reject(requeue=False)` (event sai hoặc `PermanentError`). `delivery_limit`: hết số lần giao sau lỗi tạm thời. |
| `queue` | Queue chính đã chết. Replay phải trả về đúng queue này. |
| `count` | Số lần message đi vào DLQ với cùng lý do. |
| `exchange` / `routing-keys` | Exchange và routing key lúc bị dead-letter. |

Đối chiếu với `delivery_log.error` và traceback trên stdout của worker (chỉ lỗi không xác định mới in traceback). `status=rejected` ngay lần `delivery_count=0` nghĩa là dữ liệu hoặc lỗi nghiệp vụ vĩnh viễn, không phải broker retry. `status=retry` lặp lại nghĩa là DB, broker hoặc dependency tạm thời còn lỗi lúc xử lý.

## Xử lý

Sửa dữ liệu hoặc code trước, rồi mới đưa message trở lại. Replay publish qua default exchange vào **đúng queue gốc**, giữ nguyên body và `message_id`, bỏ header `x-death`. Không publish lại `academic.events`, nếu không mọi subscriber nhận thêm một bản.

```bash
.venv/bin/python -m scripts.dlq replay --dlq finance.enrolled.dlq --queue finance.enrolled.q --limit 10
```

Bản trong DLQ chỉ bị ack sau khi broker confirm bản publish. Consumer idempotent theo `event_id`, nên replay một event đã xử lý thành công sẽ thành `duplicate`.

Message hỏng không sửa được thì xóa. Thiếu `--yes` thì lệnh dừng và không xóa:

```bash
.venv/bin/python -m scripts.dlq purge --dlq finance.enrolled.dlq --yes
```

Nếu MySQL chết lâu hơn tổng thời gian retry, message rơi vào DLQ dù nghiệp vụ vẫn đúng. Bật lại DB, kiểm tra `x-death.reason=delivery_limit`, rồi `replay`. Chỉ bật `FAULT_MODE` trên một service khi đang thử lỗi.

## Giới hạn at-most-once

Dead-letter của quorum queue mặc định là at-most-once (`x-dead-letter-strategy` không đổi). Demo một node giữ mặc định này: nếu DLQ không nhận được lúc broker dead-letter, message có thể mất, không bị giữ lại trên queue chính. DLQ không phải nơi lưu chắc chắn.

DLQ cũng là quorum queue và có delivery-limit mặc định 20. `list` trả message bằng `basic.nack(requeue=true)` để không tăng delivery-count. Đóng channel hoặc `reject` rồi xem lại nhiều lần có thể làm message biến mất. Replay sau khi đã hết nguyên nhân; message vẫn lỗi sẽ quay lại DLQ.
