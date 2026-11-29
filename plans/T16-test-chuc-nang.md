# T16. Kiểm thử chức năng TC1–TC3

| | |
|---|---|
| Jira | [THHT-22](https://tuahptit.atlassian.net/browse/THHT-22) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T09](T09-them-lms.md) (THHT-15), [T15](T15-tai-va-verify.md) (THHT-21) |
| Đang chặn | [T18](T18-readme.md) (THHT-24), [T19](T19-bao-cao.md) (THHT-25), [T20](T20-slide-demo.md) (THHT-26) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-22-test-chuc-nang`.

## Mục tiêu

Chứng minh 3 yêu cầu chức năng bắt buộc của đề.

## File tạo

```text
docs/evidence/TC1/result.md
docs/evidence/TC2/result.md
docs/evidence/TC3/result.md
```

Ảnh và log đặt cùng thư mục. Mẫu `result.md`:

```markdown
# TC<n>: <tên>
- Ngày chạy:
- Người chạy:
- Commit:
- Phiên bản RabbitMQ:
## Bước thực hiện
## Kết quả mong đợi
## Kết quả thực tế
## Bằng chứng
## Nhận xét
## Kết luận: PASS / FAIL
```

Chuẩn bị chung trước mỗi case: `make down`, `make up`, khởi động profile cần thiết, rồi `reset --yes`. Đảm bảo `FAULT_MODE=none`.

## TC1: Work Queue

1. `MODE=work_queue docker compose --profile core up -d --build`, đặt `PROCESSING_DELAY_MS=200`.
2. `load --count 100`
3. `verify --scenario s1 --expect-clean`
4. Chụp `s1.finance.work` có 3 consumer; lưu output `verify` có số lượng theo worker.

Mong đợi: PASS, 100 ID, mỗi ID đúng 1 `success`, cả 3 worker đều có việc.

## TC2: Pub/Sub

1. `MODE=pubsub docker compose --profile core --profile pubsub up -d --build`
2. `load --count 20`
3. `verify --scenario s2 --services finance,notification,analytics`
4. Chụp binding của `academic.events`, hộp thư Mailpit, số liệu Analytics.

Mong đợi: mỗi service đủ 20 ID. Finance có 3 worker nhưng mỗi ID chỉ một worker xử lý: đây là ví dụ kết hợp 2 mô hình, ghi vào nhận xét.

## TC3: Thêm subscriber

Làm theo trình tự demo trong plan T09. Chạy lại trên bản đã merge để xác nhận, lưu output `StartedAt`, `git diff`, binding, và log LMS.

## Khi FAIL

Tạo issue loại Bug trên Jira, gắn log, liên kết với task gây lỗi. Sau khi sửa thì chạy lại cả case. Giữ kết quả thật; không sửa số liệu cho đẹp.

## Tiêu chí hoàn thành

- [ ] TC1–TC3 đã chạy và ghi kết quả thực tế
- [ ] Có output của `verify.py`
- [ ] Lỗi phát hiện được tạo task Bug
