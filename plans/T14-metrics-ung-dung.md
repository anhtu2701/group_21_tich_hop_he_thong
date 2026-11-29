# T14. Metrics ứng dụng

| | |
|---|---|
| Jira | [THHT-20](https://tuahptit.atlassian.net/browse/THHT-20) |
| Ước lượng | 2 SP |
| Ưu tiên | Medium |
| Bị chặn bởi | [T06](T06-finance-worker.md) (THHT-12), [T13](T13-prometheus-grafana.md) (THHT-19) |
| Đang chặn | [T18](T18-readme.md) (THHT-24) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-20-metrics-ung-dung`.

## Mục tiêu

Thấy tốc độ, kết quả và thời gian xử lý theo từng worker.

## File tạo hoặc sửa

```text
common/metrics.py
common/consumer.py
monitoring/prometheus.yml
monitoring/grafana/dashboards/topic07.json
```

## Các bước

1. `metrics.py`:

| Metric | Loại | Label |
|---|---|---|
| `events_processed_total` | Counter | `service`, `status` |
| `event_processing_seconds` | Histogram | `service` |

   `status` nhận `success`, `duplicate`, `retry`, `rejected`. Không có label `event_id`.
2. `consumer.py`: gọi `start_http_server(METRICS_PORT)` một lần khi khởi động; đo từ lúc nhận đến trước ack hoặc reject; tăng counter đúng một lần mỗi lần giao.
3. `prometheus.yml`: thêm job `workers` với target `finance-worker-1:9100`, `finance-worker-2:9100`, `finance-worker-3:9100`, `notification:9100`, `analytics:9100`, `lms:9100`. Target của service chưa chạy sẽ DOWN, đó là bình thường.
4. Panel:

| Panel | PromQL |
|---|---|
| Tốc độ theo worker | `sum by (instance) (rate(events_processed_total{status="success"}[1m]))` |
| Lỗi và trùng | `sum by (service, status) (increase(events_processed_total{status!="success"}[1m]))` |
| Thời gian xử lý p95 | `histogram_quantile(0.95, sum by (le, service) (rate(event_processing_seconds_bucket[1m])))` |

Không cần mở cổng 9100 ra máy host.

## Kiểm tra

Chạy tải với `PROCESSING_DELAY_MS=1000`. Panel phân biệt được 3 Finance Worker. Bật `fail_times` thì đường `retry` tăng.

Counter về 0 khi worker restart, và có thể mất số liệu chưa kịp scrape khi kill. **Không dùng Grafana để đối chiếu chính xác số event**; việc đó thuộc `verify.py`.

## Tiêu chí hoàn thành

- [ ] Prometheus scrape được từng worker đang chạy
- [ ] Panel phân biệt được các worker khi chạy tải
- [ ] Không có label chứa `event_id`

## Lỗi thường gặp

- Đếm ở nhiều nhánh làm một lần giao bị tính hai lần.
- Cổng metrics lỗi làm consumer không khởi động được mà không có log rõ ràng.
