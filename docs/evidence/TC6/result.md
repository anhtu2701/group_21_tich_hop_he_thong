# TC6: Ngừng Notification 30 giây, các subscriber khác vẫn chạy

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Khởi động stack kèm profile `monitoring` (`prometheus`, `grafana`), đặt `PROCESSING_DELAY_MS=1500` cho `notification` để quan sát đường cong hàng đợi trên Prometheus/Grafana, sau đó chạy `scripts.reset --yes`.
2. Dừng riêng container `notification` bằng `docker compose stop notification`.
3. Gửi 10 sự kiện qua `scripts.load --count 10 --semester 2026-1 --output artifacts/tc6-run.json`.
4. Kiểm tra trạng thái queue (`rabbitmqctl list_queues`) và giữ `notification` tắt trong 30 giây.
5. Khởi động lại `docker compose start notification`, chờ tiêu thụ hết và đối chiếu bằng `scripts.verify --expect-clean` cùng chuỗi metric thực từ Prometheus.

## Kết quả mong đợi

- Trong thời gian `notification` ngừng chạy, `notification.enrolled.q` có `consumers=0` và giữ nguyên 10 message `messages_ready`.
- `finance` và `analytics` hoàn thành ngay 10/10 sự kiện không bị ảnh hưởng.
- Sau khi bật lại `notification`, service xử lý sạch 10/10 message và cả 3 service đạt `RESULT: PASS` với `--expect-clean`.

## Kết quả thực tế

- Trong lúc `notification` tắt, `rabbitmqctl list_queues` ghi nhận `notification.enrolled.q` có `messages_ready=10`, `consumers=0`, trong khi `finance.enrolled.q` (`consumers=3`) và `analytics.enrolled.q` (`consumers=1`) đều ở mức `messages_ready=0`.
- Chuỗi metric `rabbitmq_detailed_queue_messages_ready` lấy từ Prometheus (`http://localhost:9090/api/v1/query_range`) cho thấy `notification.enrolled.q` tăng từ `0` lên `10`, giữ phẳng ở `10` trong khoảng `35` giây (`ts=1796427759..1796427794`), rồi giảm dần (`7 -> 4 -> 1 -> 0`) ngay khi `notification` chạy lại.
- Sau khi bật lại, `scripts.verify --scenario s2 --services finance,notification,analytics --expect-clean` trả `RESULT: PASS` (`10/10` ở cả 3 service, `redelivered=0`, `retry=0`, `rejected=0`).

## Bằng chứng

![Biểu đồ Prometheus cho TC6](tc6-prometheus-chart.png)

Hình được vẽ từ dữ liệu `query_range` của Prometheus, không phải ảnh chụp Grafana. Script vẽ không nằm trong repo.

Trạng thái queue khi `notification` đang dừng:

```text
Listing queues for vhost / ...
name	type	messages_ready	messages_unacknowledged	consumers
analytics.enrolled.q	quorum	0	0	1
notification.enrolled.q	quorum	10	0	0
finance.enrolled.dlq	quorum	0	0	0
analytics.enrolled.dlq	quorum	0	0	0
s1.finance.work.dlq	quorum	0	0	0
notification.enrolled.dlq	quorum	0	0	0
finance.enrolled.q	quorum	0	0	3
s1.finance.work	quorum	0	0	0
```

Output `scripts.verify` sau khi bật lại `notification`:

```text
scenario=s2 expected=10 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: finance-worker-1=4, finance-worker-2=3, finance-worker-3=3
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=10/10 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: notification=10
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: analytics=10
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

Trạng thái queue sau khi xử lý xong:

```text
Listing queues for vhost / ...
name	type	messages_ready	messages_unacknowledged	consumers
analytics.enrolled.q	quorum	0	0	1
notification.enrolled.q	quorum	0	0	1
finance.enrolled.dlq	quorum	0	0	0
analytics.enrolled.dlq	quorum	0	0	0
s1.finance.work.dlq	quorum	0	0	0
notification.enrolled.dlq	quorum	0	0	0
finance.enrolled.q	quorum	0	0	3
s1.finance.work	quorum	0	0	0
```

## Nhận xét

Mỗi subscriber sở hữu một queue độc lập nên lỗi tạm dừng ở Notification không chặn publisher Academic và không ảnh hưởng tới tiến độ xử lý của Finance hay Analytics; broker đệm toàn bộ message cho tới khi Notification hoạt động trở lại.

## Kết luận: PASS
