# TC9: Khởi động lại RabbitMQ khi còn message chưa xử lý

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Đảm bảo toàn bộ queue đã được khai báo và trạng thái sạch bằng `scripts.reset --yes`.
2. Dừng 3 Finance Worker (`docker compose stop finance-worker-1 finance-worker-2 finance-worker-3`).
3. Gửi 20 đăng ký qua `scripts.load --count 20 --semester 2026-1 --output artifacts/tc9-run.json`.
4. Kiểm tra số lượng message trong `finance.enrolled.q` bằng `rabbitmqctl list_queues`.
5. Khởi động lại container broker (`docker compose restart rabbitmq`) và chờ `rabbitmq` đạt trạng thái `Healthy`.
6. Kiểm tra lại `rabbitmqctl list_queues` ngay sau khi broker lên lại.
7. Bật lại 3 Finance Worker (`docker compose start finance-worker-1 finance-worker-2 finance-worker-3`) và đối chiếu bằng `scripts.verify --expect-clean`.

## Kết quả mong đợi

- Cả trước và sau khi `restart rabbitmq`, queue `finance.enrolled.q` (quorum, durable) vẫn giữ nguyên 20 message persistent.
- Khi 3 Finance Worker được bật lại, toàn bộ 20 sự kiện được xử lý thành công, `verify.py` báo `RESULT: PASS`.

## Kết quả thực tế

- Trước khi restart broker: `finance.enrolled.q` có `messages_ready=20`, `consumers=0`.
- Ngay sau `docker compose restart rabbitmq` và container `rabbitmq` đạt `Healthy`: `finance.enrolled.q` vẫn giữ nguyên `messages_ready=20`, `consumers=0`.
- Sau khi bật lại 3 Finance Worker: `finance-worker-1` xử lý `6` event, `finance-worker-3` xử lý `14` event; `scripts.verify --expect-clean` đạt `RESULT: PASS` (`20/20` ở cả 3 service và `tuition_charges: ok=20/20`).

## Bằng chứng

Trước khi `restart rabbitmq`:

```text
Listing queues for vhost / ...
name	type	messages_ready	messages_unacknowledged	consumers
analytics.enrolled.q	quorum	0	0	1
notification.enrolled.q	quorum	0	0	1
finance.enrolled.dlq	quorum	0	0	0
analytics.enrolled.dlq	quorum	0	0	0
s1.finance.work.dlq	quorum	0	0	0
notification.enrolled.dlq	quorum	0	0	0
finance.enrolled.q	quorum	20	0	0
s1.finance.work	quorum	0	0	0
```

Ngay sau `restart rabbitmq`:

```text
Listing queues for vhost / ...
name	type	messages_ready	messages_unacknowledged	consumers
analytics.enrolled.q	quorum	0	0	1
notification.enrolled.q	quorum	0	0	1
finance.enrolled.dlq	quorum	0	0	0
analytics.enrolled.dlq	quorum	0	0	0
s1.finance.work.dlq	quorum	0	0	0
notification.enrolled.dlq	quorum	0	0	0
finance.enrolled.q	quorum	20	0	0
s1.finance.work	quorum	0	0	0
```

Output `scripts.verify`:

```text
scenario=s2 expected=20 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: finance-worker-1=6, finance-worker-3=14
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

## Nhận xét

Nhờ quorum queue bền vững (`durable`), message có `delivery_mode=2`, `hostname: rabbitmq` cố định và volume `rabbitmq_data` gắn với `/var/lib/rabbitmq`, dữ liệu hàng đợi được bảo toàn qua sự cố khởi động lại broker.

## Kết luận: PASS
