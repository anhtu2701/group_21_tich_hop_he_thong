# T17. Kiểm thử lỗi TC4–TC9

| | |
|---|---|
| Jira | [THHT-23](https://tuahptit.atlassian.net/browse/THHT-23) |
| Ước lượng | 5 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T10](T10-idempotency.md) (THHT-16), [T11](T11-retry-dlq.md) (THHT-17), [T15](T15-tai-va-verify.md) (THHT-21) |
| Đang chặn | [T18](T18-readme.md) (THHT-24), [T19](T19-bao-cao.md) (THHT-25), [T20](T20-slide-demo.md) (THHT-26) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-23-test-loi`.

## Mục tiêu

Chứng minh hệ thống xử lý đúng khi có lỗi.

## File tạo

```text
docs/evidence/TC4..TC9/result.md      (mẫu ở plan T16)
scripts/publish_raw.py
scripts/fixtures/missing_student_id.json
docs/fault-tests.md
```

`publish_raw.py --exchange <x> --routing-key <k> --file <json>`: publish nguyên nội dung file, persistent, có confirm và `mandatory`; unroutable thì in lỗi và thoát mã 2. Dùng exchange rỗng để gửi thẳng vào một queue.

Cách áp cấu hình lỗi cho riêng Finance (giữ nguyên `MODE` đang chạy):

```bash
FAULT_MODE=<mode> FAULT_COURSE_CODE=INT0010 MODE=pubsub docker compose --profile core up -d --force-recreate --no-deps finance-worker-1 finance-worker-2 finance-worker-3
```

Sau mỗi case tạo lại worker không có `FAULT_*`, reset dữ liệu và kiểm tra DLQ trống.

## Các test case

| TC | Cách gây lỗi | Kết quả mong đợi | Bằng chứng |
|---|---|---|---|
| TC4 | `PROCESSING_DELAY_MS=5000`, gửi 3 event, `docker compose kill finance-worker-1` khi nó đang xử lý | Dòng của worker 1 vẫn `received`; worker khác nhận lại với `redelivered=true` và `success`; đúng 1 khoản phí | log, truy vấn `delivery_log` |
| TC5 | `crash_after_commit`, gửi 1 event `INT0010` | Dòng đầu `success`, lần giao lại `duplicate`; đúng 1 khoản phí | log, 2 truy vấn |
| TC6 | `docker compose stop notification`, `load --count 10`, chờ 30 giây, `start` | Queue Notification giữ 10 message; Finance và Analytics vẫn xong; sau khi bật lại đủ 10 | `list_queues` trước và sau, `verify` |
| TC7 | `publish_raw` file thiếu `student_id` thẳng vào `finance.enrolled.q` | 1 dòng `rejected`, không retry, message ở `finance.enrolled.dlq` | log, `dlq list` |
| TC8a | `fail_times`, `FAULT_FAIL_TIMES=2` | 2 `retry` rồi 1 `success` | `delivery_log` theo thời gian |
| TC8b | `fail_always` | Hết giới hạn thì vào DLQ; sau khi tắt lỗi, `dlq replay` xử lý thành công | `delivery_log`, `dlq list`, log replay |
| TC9 | Dừng 3 Finance Worker, `load --count 20`, `docker compose restart rabbitmq`, bật worker | Trước và sau restart đều 20 message; sau đó đủ 20 `success` | `list_queues` hai lần, `verify` |

Lệnh xem queue:

```bash
docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
```

Các queue phải được khai báo trước khi publish: chạy consumer một lần trước khi dừng nó.

TC10 (tùy chọn): `publish_raw --exchange academic.events --routing-key student.unknown` phải báo unroutable.

TC6 nếu đã có Grafana: chụp thêm biểu đồ queue tăng rồi giảm, nên đặt delay 1–2 giây.

## `docs/fault-tests.md`

Ghi lệnh chính xác để chạy lại từng case và cách khôi phục.

## Tiêu chí hoàn thành

- [ ] TC4–TC9 đã chạy và ghi kết quả thực tế
- [ ] Có script hoặc lệnh để chạy lại từng tình huống
- [ ] Lỗi phát hiện được tạo task Bug

## Lỗi thường gặp

- Kill worker khi nó chưa nhận message: không chứng minh được giao lại. Xem log `received` trước.
- Chạy `make reset` trong TC9: lệnh này xóa volume.
- Quên tắt `FAULT_MODE` trước case tiếp theo.
