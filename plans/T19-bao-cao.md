# T19. Báo cáo hoàn chỉnh

| | |
|---|---|
| Jira | [THHT-25](https://tuahptit.atlassian.net/browse/THHT-25) |
| Ước lượng | 8 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T16](T16-test-chuc-nang.md) (THHT-22), [T17](T17-test-loi.md) (THHT-23), [T18](T18-readme.md) (THHT-24) |
| Đang chặn | [T21](T21-tong-duyet.md) (THHT-27) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-25-bao-cao`.

## Mục tiêu

Báo cáo nộp học phần. Toàn bộ báo cáo nằm trong một task.

## File

`docs/report/` (bản thảo và bản nộp). Nếu nhóm viết trên Google Docs hoặc Word thì lưu link và bản xuất cuối vào thư mục này.

Được viết nháp ngay sau khi T01 xong. Các task chặn áp dụng cho việc chốt bản cuối.

## Dàn ý và nguồn

| Mục | Nội dung | Nguồn | Người góp |
|---|---|---|---|
| 1. Bài toán | Bối cảnh, vì sao không gọi API trực tiếp | `docs/design.md` | người làm T01 |
| 2. Lý thuyết | Message Queue, Pub/Sub, Event-driven Integration, Producer, Consumer, Message Channel, phân phối giữa worker và giữa ứng dụng | tài liệu học phần, tài liệu RabbitMQ | cả nhóm |
| 3. So sánh | Queue và Pub/Sub; RabbitMQ, Kafka, Redis; so với REST đồng bộ | tài liệu chính thức | cả nhóm |
| 4. Kiến trúc | Sơ đồ, luồng, event schema, quy tắc nghiệp vụ | `docs/contracts.md`, `AGENTS.md` | người làm T01 |
| 5. Độ tin cậy | Confirm, ack, persistence, idempotency, retry, DLQ | T10, T11 | người làm T10, T11 |
| 6. Cài đặt | Cách chạy lại | README | người làm T18 |
| 7. Kiểm thử | Bảng TC, minh chứng, nhận xét | `docs/evidence/` | người làm T16, T17 |
| 8. Hạn chế | Xem danh sách dưới | | cả nhóm |
| 9. Công cụ AI | Công cụ đã dùng và cách nhóm kiểm tra lại | | cả nhóm |

Hạn chế tối thiểu cần nêu (bỏ mục nào đã khắc phục):

- Một node RabbitMQ: quorum queue không tạo ra high availability.
- Nhất quán cuối cùng.
- Không đảm bảo thứ tự khi có nhiều worker hoặc retry.
- Đăng ký đã lưu nhưng publish lỗi nếu không có outbox.
- Mail có thể gửi trùng nếu chết trước commit.
- Dead-letter at-most-once.
- Subscriber mới không nhận sự kiện cũ.

## Quy tắc viết

- Chỉ ghi kết quả đã chạy thật. Mỗi số liệu truy được về file trong `docs/evidence/`.
- Không viết exactly-once.
- Trích nguồn cho phần lý thuyết, viết bằng lời của nhóm.
- Tính năng chưa làm thì ghi ở hướng phát triển.

## Tiêu chí hoàn thành

- [ ] Đủ các mục trong dàn ý
- [ ] Có đủ 4 sản phẩm đề yêu cầu: báo cáo, mã nguồn và dữ liệu giả lập, hướng dẫn chạy, bằng chứng kiểm thử
- [ ] Số liệu và ảnh khớp kết quả chạy thật
- [ ] Cả nhóm đã đọc và kiểm tra
