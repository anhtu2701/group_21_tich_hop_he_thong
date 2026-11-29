# T20. Slide và kịch bản demo

| | |
|---|---|
| Jira | [THHT-26](https://tuahptit.atlassian.net/browse/THHT-26) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T16](T16-test-chuc-nang.md) (THHT-22), [T17](T17-test-loi.md) (THHT-23) |
| Đang chặn | [T21](T21-tong-duyet.md) (THHT-27) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-26-slide-demo`.

## Mục tiêu

Slide và kịch bản demo rõ ràng, có phương án dự phòng.

## File

`docs/presentation/` (slide, `demo-script.md`, ảnh và video dự phòng).

## Slide

| Phần | Nội dung |
|---|---|
| 1 | Bài toán |
| 2 | Message Queue và Pub/Sub |
| 3 | Kiến trúc 2 kịch bản |
| 4 | Độ tin cậy: ack, confirm, idempotency, retry, DLQ |
| 5 | Kết quả kiểm thử |
| 6 | Hạn chế và đánh đổi |

Tiêu chí demo chiếm 35%: giữ slide ngắn, dành thời gian cho demo. Điều chỉnh theo thời lượng giảng viên quy định.

## `demo-script.md`

Mỗi bước ghi: người trình bày, lệnh, màn hình cần mở, điều khán giả phải thấy, câu giải thích chính, cách khôi phục nếu lỗi.

Thứ tự đề xuất:

1. Chia tải (TC1), cho thấy 3 consumer và output `verify`.
2. Pub/Sub (TC2).
3. Thêm LMS không sửa publisher (TC3).
4. Một đến hai case lỗi: TC5 và TC8b.

Dùng số event nhỏ (20–30) để demo nhanh.

## Chuẩn bị

- Build image trước, không phụ thuộc mạng lúc demo.
- Có lệnh reset về trạng thái đầu.
- Quay video một lượt chạy thành công làm dự phòng; nói rõ khi đang chiếu video.

## Tiêu chí hoàn thành

- [ ] Có slide hoàn chỉnh
- [ ] Có kịch bản demo kèm lệnh đã chạy thử
- [ ] Có minh chứng dự phòng
