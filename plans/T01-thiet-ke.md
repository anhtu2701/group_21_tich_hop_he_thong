# T01. Chốt thiết kế, event schema, quy ước

| | |
|---|---|
| Jira | [THHT-7](https://tuahptit.atlassian.net/browse/THHT-7) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | không |
| Đang chặn | [T02](T02-ha-tang.md) (THHT-8), [T03](T03-module-chung.md) (THHT-9), [T04](T04-database.md) (THHT-10) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-7-thiet-ke`.

## Mục tiêu

Cả nhóm chốt thiết kế để 3 người code song song mà không phải sửa của nhau.

## File tạo hoặc sửa

- `docs/contracts.md` (đã có bản nháp, cần duyệt và chốt)
- `AGENTS.md` mục 3 (quy tắc nghiệp vụ BR-01 đến BR-16)
- `docs/design.md` (mới)

## Các bước

1. Mỗi người đọc đề chủ đề 07, `AGENTS.md`, `docs/contracts.md`.
2. Họp chốt các điểm đang là đề xuất:
   - BR-01 đến BR-16: giữ, sửa hoặc bỏ.
   - Tên exchange, queue, DLQ (mục 2 của hợp đồng).
   - Event schema và quy tắc validate (mục 3).
   - Bảng DB (mục 5) và trạng thái nhận tin (mục 6).
   - Biến môi trường và profile (mục 9, 10).
3. Viết `docs/design.md` gồm:
   - Mô tả bài toán và lý do không gọi API trực tiếp.
   - Sơ đồ thành phần cho từng kịch bản (Mermaid).
   - Sequence diagram luồng thành công: client, Academic, DB, exchange, queue, consumer, ack.
   - Sequence diagram luồng lỗi: retry rồi vào DLQ.
   - Các đánh đổi: nhất quán cuối cùng, giao lặp, thứ tự không đảm bảo, phải vận hành broker.
4. Bỏ dòng "Chưa được kiểm chứng" chỉ khi T03 và T11 đã xác nhận. Ở task này giữ nguyên.
5. Mở PR, hai người còn lại duyệt.

Mẫu sequence diagram:

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Academic
    participant X as academic.events
    participant Q as finance.enrolled.q
    participant F as Finance Worker
    C->>A: POST /enrollments
    A->>A: lưu đăng ký, commit
    A->>X: publish student.enrolled
    X->>Q: route theo binding
    X-->>A: publisher confirm
    A-->>C: 201
    Q->>F: deliver
    F->>F: transaction nghiệp vụ, commit
    F->>Q: ack
```

## Kiểm tra

- Các sơ đồ Mermaid hiển thị được trên GitHub hoặc trình xem Markdown.
- Tên trong sơ đồ trùng tên trong `docs/contracts.md`.
- Mỗi người trả lời được: ai khai báo queue, khi nào ack, `event_id` sinh ở đâu.

## Tiêu chí hoàn thành

- [ ] Có sơ đồ kiến trúc cho cả 2 kịch bản
- [ ] Event schema và tên exchange/queue đã chốt
- [ ] Cả 3 thành viên đã đọc và duyệt PR

## Lỗi thường gặp

- Gộp 2 kịch bản vào một sơ đồ khiến người đọc không thấy chúng độc lập.
- Vẽ publisher gửi thẳng vào queue ở kịch bản (ii). Publisher gửi vào exchange.
- Để mỗi người tự đặt tên rồi sửa sau.

## Bàn giao

Thông báo nhóm rằng hợp đồng đã chốt. T02, T03, T04 làm song song được.
