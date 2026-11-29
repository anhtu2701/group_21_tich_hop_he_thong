# T06. Finance Worker và chia tải

| | |
|---|---|
| Jira | [THHT-12](https://tuahptit.atlassian.net/browse/THHT-12) |
| Ước lượng | 5 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T02](T02-ha-tang.md) (THHT-8), [T03](T03-module-chung.md) (THHT-9), [T04](T04-database.md) (THHT-10) |
| Đang chặn | [T09](T09-them-lms.md) (THHT-15), [T10](T10-idempotency.md) (THHT-16), [T11](T11-retry-dlq.md) (THHT-17), [T13](T13-prometheus-grafana.md) (THHT-19), [T14](T14-metrics-ung-dung.md) (THHT-20), [T15](T15-tai-va-verify.md) (THHT-21) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-12-finance-worker`.

## Mục tiêu

3 Finance Worker chia việc trên một queue; cùng code đó làm subscriber Finance ở Pub/Sub.

## File tạo hoặc sửa

```text
finance/__init__.py
finance/worker.py
finance/handler.py
finance/topology.py
tests/test_finance.py
docker-compose.yml
```

## Các bước

1. `topology.py`: `resolve_topology(mode)`.

| `CONSUME_MODE` | queue | dlq | binding_key |
|---|---|---|---|
| `work_queue` | `s1.finance.work` | `s1.finance.work.dlq` | `None` |
| `pubsub` | `finance.enrolled.q` | `finance.enrolled.dlq` | `student.enrolled` |

2. `handler.py`: tính `amount = credits * TUITION_PER_CREDIT`, chèn `tuition_charges` bằng cursor được truyền vào. Không commit, không ack. Trạng thái `UNPAID`.
3. `worker.py`: đọc cấu hình, gọi `run_consumer(settings, "finance", queue, dlq, handler, binding_key)`.
4. Compose: `finance-worker-1`, `finance-worker-2`, `finance-worker-3` theo mẫu ở T02, profile `core`, `DB_NAME: finance_db`, `restart: "no"`. Mỗi service một `WORKER_ID`. Khai báo 3 service riêng thay vì `--scale` để tên ổn định cho test và Prometheus.
5. Truyền `PROCESSING_DELAY_MS`, `TUITION_PER_CREDIT`, `FAULT_*`. Cho phép `finance-worker-3` nhận biến riêng `WORKER3_DELAY_MS`:
   ```yaml
   PROCESSING_DELAY_MS: ${WORKER3_DELAY_MS:-${PROCESSING_DELAY_MS:-0}}
   ```
   Thêm `WORKER3_DELAY_MS=` vào `.env.example`.
6. Unit test cho công thức tính học phí và `resolve_topology`.

Task này chưa chống trùng, T10 sẽ thêm.

## Kiểm tra

```bash
MODE=work_queue docker compose --profile core up -d --build
docker compose exec rabbitmq rabbitmqctl list_queues name type messages consumers
```

- `s1.finance.work` là quorum, có 3 consumer.
- Gửi 30 đăng ký khác nhau (vòng lặp `curl`, chưa cần T15).

```sql
SELECT worker_id, COUNT(*) FROM finance_db.delivery_log WHERE status = 'success' GROUP BY worker_id;
SELECT event_id, COUNT(*) c FROM finance_db.delivery_log WHERE status = 'success' GROUP BY event_id HAVING c > 1;
```

Câu đầu tổng bằng 30, câu sau không có dòng nào.

- Đặt `WORKER3_DELAY_MS=2000`, các worker khác `200`: worker 3 thường nhận ít việc hơn.
- Chuyển sang `pubsub` (`make down`, khởi động lại): `finance.enrolled.q` được bind vào `academic.events`.

## Tiêu chí hoàn thành

- [ ] 3 worker cùng tiêu thụ một queue và chia việc (không cần chia đều tuyệt đối)
- [ ] Trong điều kiện xử lý thành công, mỗi `event_id` chỉ được một worker xử lý
- [ ] Chạy được cả 2 chế độ
- [ ] Học phí đúng công thức, trạng thái `UNPAID`

## Lỗi thường gặp

- Mỗi worker dùng một queue riêng: thành Pub/Sub, không còn chia tải.
- Bind `s1.finance.work` vào `academic.events`.
- Kết luận chia tải sai khi message xử lý quá nhanh. Dùng delay nhỏ khi demo.

## Bàn giao

Báo người làm T10, T13, T15: tên service Compose và bảng `delivery_log`.
