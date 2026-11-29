# T09. Thêm LMS mà không sửa publisher

| | |
|---|---|
| Jira | [THHT-15](https://tuahptit.atlassian.net/browse/THHT-15) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T05](T05-academic-publisher.md) (THHT-11), [T06](T06-finance-worker.md) (THHT-12), [T07](T07-notification.md) (THHT-13), [T08](T08-analytics.md) (THHT-14) |
| Đang chặn | [T16](T16-test-chuc-nang.md) (THHT-22) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-15-them-lms`.

## Mục tiêu

Thêm subscriber thứ tư mà **không sửa mã publisher**, kèm bằng chứng. Đây là yêu cầu trực tiếp của đề. Tên LMS do nhóm chọn, đề không quy định.

## File được phép tạo hoặc sửa

```text
lms/__init__.py
lms/worker.py
lms/handler.py
docker-compose.yml        (chỉ thêm service lms)
docs/evidence/TC3/
```

**Cấm sửa `academic/` và `common/`.** Nếu thấy buộc phải sửa, đó là lỗi thiết kế: dừng lại và sửa ở một task, PR riêng trước, rồi mới làm lại T09.

## Các bước

1. Ghi lại commit gốc trước khi code: `BASE=$(git rev-parse HEAD)`.
2. `worker.py`: queue `lms.enrolled.q`, DLQ `lms.enrolled.dlq`, binding `student.enrolled`.
3. `handler.py`: chèn `class_members`; trùng khóa chính thì không tạo thêm (`INSERT ... ON DUPLICATE KEY UPDATE joined_at = joined_at`).
4. Compose: service `lms`, profile `lms`, `DB_NAME: lms_db`. Không đụng khối của `academic`.
5. Chạy demo theo trình tự dưới và lưu output.

## Trình tự demo

```bash
MODE=pubsub docker compose --profile core --profile pubsub up -d --build
docker inspect -f '{{.State.StartedAt}} {{.Image}}' $(docker compose ps -q academic)
```

1. Gửi đăng ký A. Ba subscriber nhận.
2. Thêm LMS:
   ```bash
   MODE=pubsub docker compose --profile lms up -d --build --no-deps lms
   ```
3. Kiểm tra `lms.enrolled.q` và binding mới.
4. Gửi đăng ký B. Cả 4 subscriber nhận B.
5. Kiểm tra LMS **không có A** (BR-15).
6. Thu bằng chứng:
   ```bash
   docker inspect -f '{{.State.StartedAt}} {{.Image}}' $(docker compose ps -q academic)
   git diff --stat $BASE -- academic common
   git diff $BASE -- docker-compose.yml
   ```
   Thời điểm khởi động và image của academic không đổi; lệnh diff đầu không in gì.

`--no-deps` để Compose không tạo lại service khác.

## Tiêu chí hoàn thành

- [ ] LMS nhận được sự kiện publish sau khi đăng ký
- [ ] Publisher không sửa mã, không khởi động lại
- [ ] Có output `StartedAt` trước và sau, `git diff`, ảnh queue và binding mới

## Lỗi thường gặp

- Chạy `up --build` cho toàn bộ stack khiến academic bị tạo lại, mất bằng chứng.
- Đổi `MODE` giữa chừng.
- Mong LMS nhận sự kiện cũ. Queue chỉ nhận message được định tuyến sau khi đã bind.
