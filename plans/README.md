# Kế hoạch thực hiện

21 task, ứng với THHT-7 đến THHT-27 trên [Jira](https://tuahptit.atlassian.net/jira/software/projects/THHT/boards/3). Liên kết phụ thuộc ở đây khớp với liên kết blocked-by trên Jira.

## Cách dùng

1. Chọn task mà mọi task chặn nó đã merge.
2. Đọc `AGENTS.md`, `docs/contracts.md`, rồi plan của task.
3. Tạo nhánh theo tên ghi trong plan.
4. Làm theo các bước, chạy phần **Kiểm tra**, ghi kết quả vào mô tả PR.
5. Review, merge, chuyển task trên Jira sang Done.

Plan viết trước khi có code. Đoạn code và lệnh trong plan là hướng dẫn, **chưa được chạy kiểm chứng**. Khi thực tế khác plan, sửa plan trong cùng PR.

## Danh sách

| Task | Jira | Nội dung | SP | Bị chặn bởi |
|---|---|---|---|---|
| [T01](T01-thiet-ke.md) | THHT-7 | Chốt thiết kế, event schema, quy ước | 2 | – |
| [T02](T02-ha-tang.md) | THHT-8 | Repo và Docker Compose cho hạ tầng | 3 | T01 |
| [T03](T03-module-chung.md) | THHT-9 | Module dùng chung | 3 | T01 |
| [T04](T04-database.md) | THHT-10 | Database và dữ liệu giả lập | 2 | T01 |
| [T05](T05-academic-publisher.md) | THHT-11 | Academic API và Publisher | 5 | T02, T03, T04 |
| [T06](T06-finance-worker.md) | THHT-12 | Finance Worker và chia tải | 5 | T02, T03, T04 |
| [T07](T07-notification.md) | THHT-13 | Notification Service | 3 | T02, T03, T04 |
| [T08](T08-analytics.md) | THHT-14 | Analytics Service | 2 | T02, T03, T04 |
| [T09](T09-them-lms.md) | THHT-15 | Thêm LMS mà không sửa publisher | 2 | T05, T06, T07, T08 |
| [T10](T10-idempotency.md) | THHT-16 | Idempotency cho consumer | 3 | T06 |
| [T11](T11-retry-dlq.md) | THHT-17 | Retry có giới hạn và DLQ | 5 | T06, T07, T08 |
| [T12](T12-outbox.md) | THHT-18 | (Tùy chọn) Transactional Outbox | 3 | T05 |
| [T13](T13-prometheus-grafana.md) | THHT-19 | Prometheus, Grafana, dashboard RabbitMQ | 3 | T02, T06 |
| [T14](T14-metrics-ung-dung.md) | THHT-20 | Metrics ứng dụng | 2 | T06, T13 |
| [T15](T15-tai-va-verify.md) | THHT-21 | Script tạo tải và verify.py | 3 | T05, T06 |
| [T16](T16-test-chuc-nang.md) | THHT-22 | Kiểm thử chức năng TC1–TC3 | 2 | T09, T15 |
| [T17](T17-test-loi.md) | THHT-23 | Kiểm thử lỗi TC4–TC9 | 5 | T10, T11, T15 |
| [T18](T18-readme.md) | THHT-24 | README và chạy trên máy sạch | 2 | T14, T16, T17 |
| [T19](T19-bao-cao.md) | THHT-25 | Báo cáo hoàn chỉnh | 8 | T16, T17, T18 |
| [T20](T20-slide-demo.md) | THHT-26 | Slide và kịch bản demo | 3 | T16, T17 |
| [T21](T21-tong-duyet.md) | THHT-27 | Tổng duyệt và ôn vấn đáp | 2 | T18, T19, T20 |

## Đợt thực hiện theo phụ thuộc

Task cùng đợt không chặn nhau. Đây là thứ tự sớm nhất có thể, không phải sprint.

| Đợt | Task |
|---|---|
| 1 | T01 |
| 2 | T02, T03, T04 |
| 3 | T05, T06, T07, T08 |
| 4 | T09, T10, T11, T12, T13, T15 |
| 5 | T14, T16, T17 |
| 6 | T18, T20 |
| 7 | T19 |
| 8 | T21 |

T19 được viết nháp ngay sau T01. T12 là tùy chọn.

## Tránh xung đột

- T05–T09 cùng sửa `docker-compose.yml`: mỗi task chỉ thêm khối service của mình, merge `main` vào nhánh thường xuyên.
- T10, T11, T14 cùng sửa `common/consumer.py`: nên merge lần lượt T10, T11, T14.
- T09 không được sửa `academic/` và `common/`.

## Mã test case

| Mã | Nội dung | Task |
|---|---|---|
| TC1–TC3 | Chia tải, Pub/Sub, thêm subscriber | T16 |
| TC4–TC9 | Lỗi và ngoại lệ | T17 |
| TC10 | (Tùy chọn) Unroutable | T05, T17 |
| TC11 | (Tùy chọn) Outbox | T12 |
