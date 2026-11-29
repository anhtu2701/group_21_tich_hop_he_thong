# T21. Tổng duyệt và ôn vấn đáp

| | |
|---|---|
| Jira | [THHT-27](https://tuahptit.atlassian.net/browse/THHT-27) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T18](T18-readme.md) (THHT-24), [T19](T19-bao-cao.md) (THHT-25), [T20](T20-slide-demo.md) (THHT-26) |
| Đang chặn | không |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-27-tong-duyet`.

## Mục tiêu

Mỗi người hiểu và giải thích được toàn bộ kiến trúc, luồng dữ liệu, cơ chế tích hợp.

## Các bước

1. Mỗi người giải thích cho 2 người còn lại phần mình làm, có mở code.
2. Đổi vai: mỗi người trình bày phần **không** do mình làm.
3. Chạy trọn kịch bản demo trên máy sẽ dùng khi bảo vệ, canh thời gian.
4. Hỏi đáp chéo theo danh sách dưới.
5. Ghi lỗi vào Jira, xử lý rồi chạy lại.

## Câu hỏi luyện tập và ý chính

| Câu hỏi | Ý cần có |
|---|---|
| Queue và Pub/Sub khác nhau thế nào? Kết hợp được không? | Chia việc giữa consumer của một queue; sao chép qua nhiều queue. Finance 3 worker trong Pub/Sub |
| RabbitMQ producer gửi vào đâu? | Exchange; default exchange định tuyến theo tên queue |
| Publisher confirm khác consumer ack? | Broker xác nhận với publisher; consumer xác nhận đã xử lý với broker |
| Confirm có nghĩa consumer đã xử lý? | Không |
| `mandatory` bảo vệ được gì? | Báo khi không queue nào nhận; không phát hiện thiếu một trong nhiều subscriber |
| Durable queue đã đủ chưa? | Cần message persistent, confirm, volume; và giới hạn của một node |
| Vì sao xử lý trùng? Chống thế nào? | Mất kết nối trước ack; `processed_events` cùng transaction |
| Có exactly-once không? | Không. At-least-once + idempotent |
| `prefetch=1` để làm gì? | Không giao thêm khi consumer còn message chưa ack; đánh đổi thông lượng |
| `reject` khác `nack` ở đây? | Từ 4.3, `nack` requeue không tăng delivery-count |
| Thêm worker khác thêm subscriber? | Cùng queue so với queue mới |
| Subscriber mới có nhận sự kiện cũ? | Không |
| Event khác command? | Thông báo điều đã xảy ra so với yêu cầu làm việc gì |
| Đánh đổi khi dùng broker? | Nhất quán cuối cùng, khó debug hơn, vận hành broker, quản lý hợp đồng |

Trả lời theo những gì nhóm đã quan sát được; nếu kết quả thực tế khác bảng này thì dùng kết quả thực tế.

## Tiêu chí hoàn thành

- [ ] Demo chạy trọn vẹn ít nhất một lần theo kịch bản
- [ ] Mỗi người giải thích được cả phần không do mình làm
- [ ] Vấn đề phát hiện khi tổng duyệt đã được xử lý hoặc ghi nhận
