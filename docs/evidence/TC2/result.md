# TC2: Pub/Sub

- Ngày chạy: 2026-12-05 (giờ VN; artifact run-20261204T165916Z.json có timestamp UTC 2026-12-04T16:58:33Z)
- Người chạy: Phương Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4 (`rabbitmq:4.4-management`)

## Bước thực hiện

1. Khởi động stack với `MODE=pubsub`, profile `core` và `pubsub`.
2. Nạp 20 đăng ký.
3. Chạy `verify --scenario s2 --services finance,notification,analytics`.
4. Kiểm tra binding của `academic.events`, Mailpit và số liệu Analytics.

## Kết quả mong đợi

Finance, Notification và Analytics mỗi service nhận đủ 20 event ID. Trong Finance, mỗi event ID chỉ được một trong ba worker xử lý.

## Kết quả thực tế

Ngày trong header được điền theo yêu cầu. Lưu ý: `verify-s2.log` không chứa timestamp; artifact `run-20261204T165916Z.json` có `run_id` với timestamp UTC `2026-12-04T16:58:33Z`, tương đương 2026-12-04 23:58:33 giờ VN, nên artifact này không xác nhận ngày 2026-12-05.

Output nguyên văn từ `verify-s2.log`:

```text
scenario=s2 expected=20 expect_clean=False
[finance] PASS queue=finance.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: finance-worker-1=7, finance-worker-2=7, finance-worker-3=6
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=20/20 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: notification=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: analytics=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

Output nguyên văn từ `analytics-count.log` không có nội dung. Ảnh Analytics hiển thị `total_processed` bằng `20`; `verify-s2.log` cũng ghi nhận Analytics thành công `20/20`.

## Bằng chứng

- `bindings.png`
- `mailpit.png`
- `analytics.png`
- `verify-s2.log`
- `analytics-count.log`

## Nhận xét

Hệ thống kết hợp hai mô hình. Pub/Sub dùng exchange `academic.events` fan-out sự kiện đến ba queue độc lập của `finance`, `notification` và `analytics`; từng service nhận đủ 20 event ID. Bên trong queue Finance, ba worker cạnh tranh xử lý một message: kết quả 7, 7 và 6 cho thấy tải được chia giữa nhóm worker, trong khi mỗi event ID chỉ có một lần success. Đây là Work Queue nội bộ của Finance cùng lúc với Pub/Sub giữa các service.

## Kết luận: PASS
