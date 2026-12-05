# TC1: Work Queue
- Ngày chạy: 2026-12-05 (giờ VN; log UTC bắt đầu lúc 2026-12-04T17:26:50.192Z)
- Người chạy: Phương Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4 (`rabbitmq:4.4-management`)

## Bước thực hiện
1. Khởi động stack với `MODE=work_queue`, ba Finance Worker và `PROCESSING_DELAY_MS=200`.
2. Nạp 100 đăng ký.
3. Chạy `verify --scenario s1 --expect-clean` và kiểm tra queue `s1.finance.work` có ba consumer.

## Kết quả mong đợi
100 event ID được xử lý thành công đúng một lần; cả ba worker đều có việc và không có retry, duplicate hoặc rejected.

## Kết quả thực tế
Output nguyên văn từ `verify-s1.log`:

```text
scenario=s1 expected=100 expect_clean=True
[finance] PASS queue=s1.finance.work success=100/100 missing=0 duplicate_success=0
  workers: finance-worker-1=33, finance-worker-2=33, finance-worker-3=34
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=100/100 missing=0 duplicate=0
RESULT: PASS
```

Trích đoạn nguyên văn từ `finance-workers.log`:

```text
finance-worker-1-1  | {"ts": "2026-12-04T17:26:50.192Z", "event_id": "c3d5c386-696a-449a-bea5-7a0199ce563d", "service": "finance", "worker_id": "finance-worker-1", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "received", "error": null}
finance-worker-1-1  | {"ts": "2026-12-04T17:26:50.401Z", "event_id": "c3d5c386-696a-449a-bea5-7a0199ce563d", "service": "finance", "worker_id": "finance-worker-1", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
finance-worker-2-1  | {"ts": "2026-12-04T17:26:52.324Z", "event_id": "825fe258-c015-4131-b734-7f8df1e1c99c", "service": "finance", "worker_id": "finance-worker-2", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "received", "error": null}
finance-worker-2-1  | {"ts": "2026-12-04T17:26:52.537Z", "event_id": "825fe258-c015-4131-b734-7f8df1e1c99c", "service": "finance", "worker_id": "finance-worker-2", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
finance-worker-3-1  | {"ts": "2026-12-04T17:26:48.080Z", "event_id": "c52a5b56-8c3f-4bcb-bb99-90765bc98abd", "service": "finance", "worker_id": "finance-worker-3", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "received", "error": null}
finance-worker-3-1  | {"ts": "2026-12-04T17:26:48.297Z", "event_id": "c52a5b56-8c3f-4bcb-bb99-90765bc98abd", "service": "finance", "worker_id": "finance-worker-3", "queue": "s1.finance.work", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
```

Ảnh RabbitMQ ghi nhận `Consumers (3)` trên `s1.finance.work`, với `Prefetch count` là `1` cho mỗi consumer. Số lượng xử lý theo worker là 33, 33 và 34; chênh lệch một event phù hợp với cơ chế phân phối tròn vòng giữa ba consumer đang hoạt động.

## Bằng chứng
- `consumers.png`
- `finance-workers.log`
- `verify-s1.log`

## Nhận xét
Queue `s1.finance.work` có ba consumer: `finance-worker-1`, `finance-worker-2` và `finance-worker-3`. Kết quả lần lượt 33, 33, 34 cho thấy tải được chia gần đều theo cơ chế round-robin; độ lệch một message là kết quả hợp lý khi tổng 100 không chia hết cho ba. Kiểm tra xác nhận cả 100 ID thành công đúng một lần và không có delivery bị redeliver, duplicate, retry hay rejected.

## Kết luận: PASS
