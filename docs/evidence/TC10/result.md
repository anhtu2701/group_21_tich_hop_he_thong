# TC10 (Tùy chọn): Message không định tuyến được với mandatory=True

- Ngày chạy: 2026-12-05
- Người chạy: Nguyen Quang Tuan Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

Chạy `scripts.publish_raw` gửi message vào exchange `academic.events` với routing key không có binding nào (`student.unknown`):

```bash
.venv/bin/python -m scripts.publish_raw --exchange academic.events --routing-key student.unknown --file scripts/fixtures/missing_student_id.json
```

## Kết quả mong đợi

Do publisher bật `mandatory=True` và `confirm_delivery()`, broker trả về message không định tuyến được (`UnroutableError`), script in lỗi và thoát với mã `2`.

## Kết quả thực tế

Lệnh in thông báo `UnroutableError` ra `stderr` và thoát đúng mã `2`.

## Bằng chứng

```text
exit_code=2
unroutable message for exchange='academic.events' routing_key='student.unknown': UnroutableError: 1 unroutable messages returned by broker
```

## Nhận xét

Cơ chế `mandatory=True` ngăn việc âm thầm đánh rơi message khi chưa có queue nào bind khớp routing key.

## Kết luận: PASS
