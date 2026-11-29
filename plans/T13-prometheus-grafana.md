# T13. Prometheus, Grafana, dashboard RabbitMQ

| | |
|---|---|
| Jira | [THHT-19](https://tuahptit.atlassian.net/browse/THHT-19) |
| Ước lượng | 3 SP |
| Ưu tiên | Medium |
| Bị chặn bởi | [T02](T02-ha-tang.md) (THHT-8), [T06](T06-finance-worker.md) (THHT-12) |
| Đang chặn | [T14](T14-metrics-ung-dung.md) (THHT-20) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-19-prometheus-grafana`.

## Mục tiêu

Nhìn được số message ready, unacked, số consumer và DLQ theo từng queue.

## File tạo hoặc sửa

```text
infra/rabbitmq/enabled_plugins
monitoring/prometheus.yml
monitoring/grafana/provisioning/datasources/prometheus.yml
monitoring/grafana/provisioning/dashboards/dashboards.yml
monitoring/grafana/dashboards/topic07.json
docker-compose.yml
.env.example
```

## Các bước

1. `enabled_plugins`, nội dung một dòng:
   ```erlang
   [rabbitmq_management,rabbitmq_prometheus].
   ```
   Mount vào `/etc/rabbitmq/enabled_plugins:ro`.
2. `prometheus.yml`:
   ```yaml
   global:
     scrape_interval: 5s

   scrape_configs:
     - job_name: rabbitmq
       static_configs:
         - targets: ["rabbitmq:15692"]
     - job_name: rabbitmq-queues
       metrics_path: /metrics/detailed
       params:
         family: ["queue_coarse_metrics", "queue_consumer_count"]
       static_configs:
         - targets: ["rabbitmq:15692"]
   ```
3. Compose: `prometheus` và `grafana`, profile `monitoring`. Chọn phiên bản ổn định hiện hành và **ghim tag cụ thể**, không dùng `latest`. Cổng `127.0.0.1:9090:9090` và `127.0.0.1:3001:3000`. Mật khẩu Grafana từ `GRAFANA_PASSWORD`, thêm vào `.env.example`.
4. Provision datasource (đặt `uid` cố định `prometheus`) và thư mục dashboard.
5. Dashboard:

| Panel | PromQL |
|---|---|
| Message ready | `rabbitmq_detailed_queue_messages_ready` |
| Unacked | `rabbitmq_detailed_queue_messages_unacked` |
| Consumer mỗi queue | `rabbitmq_detailed_queue_consumers` |
| DLQ | `rabbitmq_detailed_queue_messages_ready{queue=~".*dlq.*"}` |

6. Tạo panel trên UI rồi export JSON vào repo.

## Kiểm tra

```bash
docker compose exec rabbitmq rabbitmq-diagnostics -q check_port_listener 15692
docker compose --profile monitoring up -d
```

- Đối chiếu tên metric thật: mở `/metrics/detailed?family=queue_coarse_metrics&family=queue_consumer_count` (gọi từ trong mạng Compose, hoặc tạm map cổng 15692).
- http://localhost:9090/targets: 2 target RabbitMQ UP.
- Xóa volume Grafana, khởi động lại: datasource và dashboard tự có.
- Tắt profile monitoring: luồng chính vẫn chạy.

## Tiêu chí hoàn thành

- [ ] Các target RabbitMQ trên Prometheus UP
- [ ] Chạy Compose là có sẵn datasource và dashboard
- [ ] Thấy số liệu theo từng queue
- [ ] Tắt monitoring thì phần lõi vẫn chạy

## Lỗi thường gặp

- Chỉ scrape `/metrics`: số liệu bị gộp, không tách theo queue.
- Datasource `uid` trong dashboard JSON không khớp file provision.
- Dùng cổng 3000 trùng với dev server khác.
