# Quy trình kiểm thử lỗi và khôi phục (TC4–TC10)

Tài liệu ghi lại lệnh chính xác để tái hiện từng tình huống lỗi từ `TC4` đến `TC9` (kèm `TC10` tùy chọn) và cách đưa hệ thống về trạng thái sạch sau mỗi case.

## Chuẩn bị chung

Khởi động hệ thống ở chế độ `pubsub` (bật thêm `monitoring` khi cần quan sát biểu đồ Grafana ở `TC6`) và đảm bảo mọi consumer đã chạy ít nhất một lần để khai báo queue, DLQ và binding:

```bash
MODE=pubsub OUTBOX_ENABLED=false PROCESSING_DELAY_MS=0 FAULT_MODE=none FAULT_COURSE_CODE= \
  docker compose --profile core --profile pubsub --profile monitoring up -d --build
```

Môi trường trên máy host cho các script trong `scripts/` (tự đọc `.env`, mặc định `RABBITMQ_HOST=localhost`, `DB_HOST=localhost`, `DB_PORT=3307`):

```bash
.venv/bin/python -m scripts.reset --yes
```

Trên Windows PowerShell, thay `.venv/bin/python` bằng `.\.venv\Scripts\python.exe` và gán biến môi trường qua `$env:TEN_BIEN = "..."` trước lệnh `docker compose`.

`scripts.dlq` (dùng ở TC7, TC8) **không** tự đọc `.env`. Đặt biến cho phiên terminal trước khi chạy:

```bash
export RABBITMQ_HOST=localhost $(grep -E '^RABBITMQ_(USER|PASSWORD)=' .env)
```

fish: `export RABBITMQ_HOST=localhost (grep -E '^RABBITMQ_(USER|PASSWORD)=' .env)`

PowerShell:

```powershell
Get-Content .env | Where-Object { $_ -match '^RABBITMQ_(USER|PASSWORD)=' } | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
$env:RABBITMQ_HOST = "localhost"
```

Số liệu của `rabbitmqctl list_queues` cập nhật trễ vài giây, nên chờ khoảng 10 giây sau thao tác rồi mới đọc.

### Khôi phục chuẩn sau mỗi test case

Thực hiện sau mọi case có thay đổi `FAULT_MODE`, `PROCESSING_DELAY_MS` hoặc dừng container:

```bash
FAULT_MODE=none FAULT_COURSE_CODE= PROCESSING_DELAY_MS=0 MODE=pubsub \
  docker compose --profile core --profile pubsub up -d --force-recreate --no-deps \
  finance-worker-1 finance-worker-2 finance-worker-3 notification analytics

.venv/bin/python -m scripts.reset --yes
sleep 10
docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
```

Mọi queue chính và DLQ phải có `messages_ready = 0` và `messages_unacknowledged = 0`.

---

## TC4: Kill worker trước khi ack

1. Đặt độ trễ xử lý `5000ms` cho các Finance Worker:
   ```bash
   FAULT_MODE=none FAULT_COURSE_CODE= PROCESSING_DELAY_MS=5000 MODE=pubsub \
     docker compose --profile core up -d --force-recreate --no-deps \
     finance-worker-1 finance-worker-2 finance-worker-3
   .venv/bin/python -m scripts.reset --yes
   ```
2. Gửi 3 đăng ký:
   ```bash
   .venv/bin/python -m scripts.load --count 3 --semester 2026-1 --output artifacts/tc4-run.json
   ```
3. Kiểm tra `docker compose logs finance-worker-1` đã xuất hiện dòng `"status":"received"`, lập tức kill tiến trình worker đang xử lý dở:
   ```bash
   docker compose kill finance-worker-1
   ```
4. Chờ worker còn lại nhận bản giao lại và kiểm tra:
   ```bash
   .venv/bin/python -m scripts.verify --run artifacts/tc4-run.json --scenario s2 --services finance,notification,analytics
   echo "SELECT id, event_id, worker_id, redelivered, delivery_count, status, received_at, processed_at FROM finance_db.delivery_log ORDER BY id;" | \
     docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot -t'
   ```
5. Chạy bước **Khôi phục chuẩn**.

---

## TC5: Worker chết sau commit DB, trước khi gửi ack

1. Cấu hình `FAULT_MODE=crash_after_commit` cho mã `INT0010` trên riêng Finance:
   ```bash
   FAULT_MODE=crash_after_commit FAULT_COURSE_CODE=INT0010 PROCESSING_DELAY_MS=0 MODE=pubsub \
     docker compose --profile core up -d --force-recreate --no-deps \
     finance-worker-1 finance-worker-2 finance-worker-3
   .venv/bin/python -m scripts.reset --yes
   ```
2. Gửi 1 đăng ký thuộc học phần `INT0010`:
   ```bash
   .venv/bin/python -m scripts.load --count 1 --semester 2026-1 --course INT0010 --output artifacts/tc5-run.json
   ```
3. Đối chiếu kết quả và truy vấn chống trùng:
   ```bash
   .venv/bin/python -m scripts.verify --run artifacts/tc5-run.json --scenario s2 --services finance,notification,analytics
   echo "SELECT id, event_id, worker_id, redelivered, delivery_count, status FROM finance_db.delivery_log ORDER BY id;
      SELECT id, event_id, student_id, course_code, amount, status FROM finance_db.tuition_charges;" | \
     docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot -t'
   ```
4. Chạy bước **Khôi phục chuẩn**.

---

## TC6: Ngừng một subscriber trong 30 giây, các subscriber khác vẫn chạy

1. Đặt độ trễ `1500ms` cho Notification để quan sát rõ độ dốc hàng đợi trên Grafana (`http://localhost:3001`):
   ```bash
   PROCESSING_DELAY_MS=1500 MODE=pubsub \
     docker compose --profile pubsub up -d --force-recreate --no-deps notification
   .venv/bin/python -m scripts.reset --yes
   ```
2. Dừng riêng `notification`, phát 10 sự kiện và chờ 30 giây:
   ```bash
   docker compose stop notification
   .venv/bin/python -m scripts.load --count 10 --semester 2026-1 --output artifacts/tc6-run.json
   .venv/bin/python -m scripts.verify --run artifacts/tc6-run.json --scenario s2 --services finance,analytics --expect-clean
   docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
   sleep 30
   ```
3. Khởi động lại `notification` và đối chiếu cả 3 subscriber:
   ```bash
   docker compose start notification
   .venv/bin/python -m scripts.verify --run artifacts/tc6-run.json --scenario s2 --services finance,notification,analytics --expect-clean
   docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
   ```
4. Chạy bước **Khôi phục chuẩn**.

---

## TC7: Sự kiện thiếu trường bắt buộc vào thẳng DLQ

1. Đảm bảo hệ thống ở trạng thái sạch (`FAULT_MODE=none`), xóa dữ liệu cũ bằng `scripts.reset --yes`.
2. Gửi nguyên văn file thiếu `data.student_id` thẳng vào `finance.enrolled.q` qua default exchange:
   ```bash
   .venv/bin/python -m scripts.publish_raw --exchange "" --routing-key finance.enrolled.q --file scripts/fixtures/missing_student_id.json
   ```
3. Kiểm tra dòng `rejected` (không retry) và message trong `finance.enrolled.dlq`:
   ```bash
   echo "SELECT id, event_id, worker_id, delivery_count, status, error FROM finance_db.delivery_log ORDER BY id;" | \
     docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot -t'
   .venv/bin/python -m scripts.dlq list --dlq finance.enrolled.dlq
   ```
4. Dọn DLQ và DB bằng bước **Khôi phục chuẩn** (`scripts.reset --yes` hoặc `scripts.dlq purge --dlq finance.enrolled.dlq --yes`).

---

## TC8: Lỗi tạm thời phục hồi (TC8a) và lỗi kéo dài vào DLQ rồi replay (TC8b)

### TC8a: Thử lại có giới hạn rồi thành công (`fail_times`)

```bash
FAULT_MODE=fail_times FAULT_FAIL_TIMES=2 FAULT_COURSE_CODE=INT0010 PROCESSING_DELAY_MS=0 MODE=pubsub \
  docker compose --profile core up -d --force-recreate --no-deps \
  finance-worker-1 finance-worker-2 finance-worker-3
.venv/bin/python -m scripts.reset --yes

.venv/bin/python -m scripts.load --count 1 --semester 2026-1 --course INT0010 --output artifacts/tc8a-run.json
.venv/bin/python -m scripts.verify --run artifacts/tc8a-run.json --scenario s2 --services finance,notification,analytics
echo "SELECT id, event_id, worker_id, delivery_count, status, received_at, processed_at FROM finance_db.delivery_log ORDER BY id;" | \
  docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot -t'
```

### TC8b: Vượt giới hạn retry, rơi vào DLQ, khắc phục lỗi và `replay`

```bash
FAULT_MODE=fail_always FAULT_COURSE_CODE=INT0010 PROCESSING_DELAY_MS=0 MODE=pubsub \
  docker compose --profile core up -d --force-recreate --no-deps \
  finance-worker-1 finance-worker-2 finance-worker-3
.venv/bin/python -m scripts.reset --yes

.venv/bin/python -m scripts.load --count 1 --semester 2026-1 --course INT0010 --output artifacts/tc8b-run.json
```

Chờ hết các lượt delayed retry cho tới khi message chuyển sang `finance.enrolled.dlq`, kiểm tra DLQ, tắt lỗi rồi replay về lại `finance.enrolled.q`:

```bash
.venv/bin/python -m scripts.dlq list --dlq finance.enrolled.dlq

FAULT_MODE=none FAULT_COURSE_CODE= PROCESSING_DELAY_MS=0 MODE=pubsub \
  docker compose --profile core up -d --force-recreate --no-deps \
  finance-worker-1 finance-worker-2 finance-worker-3

.venv/bin/python -m scripts.dlq replay --dlq finance.enrolled.dlq --queue finance.enrolled.q --limit 10
.venv/bin/python -m scripts.verify --run artifacts/tc8b-run.json --scenario s2 --services finance,notification,analytics
echo "SELECT id, event_id, worker_id, delivery_count, status, received_at, processed_at FROM finance_db.delivery_log ORDER BY id;" | \
  docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot -t'
```

Chạy bước **Khôi phục chuẩn**.

---

## TC9: Khởi động lại RabbitMQ khi queue còn message chưa xử lý

1. Đảm bảo `finance.enrolled.q` đã tồn tại, reset dữ liệu rồi dừng cả 3 Finance Worker:
   ```bash
   .venv/bin/python -m scripts.reset --yes
   docker compose stop finance-worker-1 finance-worker-2 finance-worker-3
   ```
2. Gửi 20 đăng ký và ghi nhận số lượng message trong `finance.enrolled.q` trước khi restart broker:
   ```bash
   .venv/bin/python -m scripts.load --count 20 --semester 2026-1 --output artifacts/tc9-run.json
   sleep 10
   docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
   ```
3. Khởi động lại container `rabbitmq` (không dùng `make reset` vì lệnh đó xóa volume):
   ```bash
   docker compose restart rabbitmq
   ```
4. Chờ `rabbitmq` healthy, kiểm tra lại `finance.enrolled.q` vẫn còn đủ 20 message, sau đó bật lại 3 Finance Worker và đối chiếu:
   ```bash
   docker compose up -d --wait rabbitmq
   docker compose exec rabbitmq rabbitmqctl list_queues name type messages_ready messages_unacknowledged consumers
   docker compose start finance-worker-1 finance-worker-2 finance-worker-3
   .venv/bin/python -m scripts.verify --run artifacts/tc9-run.json --scenario s2 --services finance,notification,analytics
   ```
5. Chạy bước **Khôi phục chuẩn**.

---

## TC10 (Tùy chọn): Message không định tuyến được với `mandatory=True`

Gửi sự kiện với routing key không khớp bất kỳ binding nào trên `academic.events`:

```bash
.venv/bin/python -m scripts.publish_raw --exchange academic.events --routing-key student.unknown --file scripts/fixtures/missing_student_id.json
echo $?
```

Lệnh in thông báo `unroutable` ra `stderr` và thoát với mã `2`.
