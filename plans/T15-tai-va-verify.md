# T15. Script tạo tải và verify.py

| | |
|---|---|
| Jira | [THHT-21](https://tuahptit.atlassian.net/browse/THHT-21) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T05](T05-academic-publisher.md) (THHT-11), [T06](T06-finance-worker.md) (THHT-12) |
| Đang chặn | [T16](T16-test-chuc-nang.md) (THHT-22), [T17](T17-test-loi.md) (THHT-23) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-21-tai-va-verify`.

## Mục tiêu

Tạo tải và tự đối chiếu kết quả, in PASS hoặc FAIL.

## File tạo

```text
scripts/__init__.py
scripts/load.py
scripts/verify.py
scripts/reset.py
tests/test_verify.py
README.md              (cách chạy script)
```

## Môi trường

Script chạy trên máy host:

```bash
make venv
set -a; . ./.env; set +a
export RABBITMQ_HOST=localhost DB_HOST=localhost DB_PORT=3307
```

## `load.py`

```bash
.venv/bin/python -m scripts.load --count 100 --semester 2026-1
```

- Sinh `count` cặp (sinh viên, học phần) không trùng trong học kỳ, tối đa 200. Quá 200 thì báo lỗi.
- Gọi `POST /enrollments`; có tùy chọn `--course` để chỉ dùng một mã (cho test lỗi).
- Ghi `artifacts/run-<timestamp>.json`:
  ```json
  {"run_id": "...", "requested": 100, "events": [{"event_id": "...", "course_code": "INT0001"}], "failures": []}
  ```
- Có bất kỳ request nào lỗi thì thoát mã khác 0.

## `verify.py`

```bash
.venv/bin/python -m scripts.verify --run artifacts/run-....json --scenario s1
.venv/bin/python -m scripts.verify --run artifacts/run-....json --scenario s2 --services finance,notification,analytics
```

Kết nối DB bằng user `verifier`. Chờ tối đa `--timeout` (mặc định 60 giây) cho tới khi đủ, queue chính không còn message chờ giao (đọc trực tiếp từ broker) và kết quả không đổi trong 3 giây.

| Kiểm tra | s1 | s2 |
|---|---|---|
| Mỗi `event_id` trong run có đúng 1 `success` | trên queue `s1.finance.work` | trên queue của từng service |
| Không thiếu ID | có | có, cho từng service |
| Finance có đúng 1 `tuition_charges` mỗi ID | có | có |
| Thống kê theo worker, số `redelivered`, `duplicate`, `retry`, `rejected` | in ra | in ra |

Lọc theo `event_id` của run, nên dữ liệu cũ không làm sai kết quả. Thêm `--expect-clean` để FAIL khi có `redelivered`, `duplicate`, `retry` hoặc `rejected` (dùng cho TC1).

Thoát mã 0 khi PASS, 1 khi FAIL, liệt kê ID thiếu hoặc thừa. Tách logic so sánh thành hàm thuần để unit test.

## `reset.py`

Yêu cầu `--yes`. Xóa dữ liệu `enrollments`, `published_events`, bảng log, chống trùng và bảng nghiệp vụ; giữ sinh viên, học phần; purge các queue và DLQ đang tồn tại. Dùng tài khoản root từ `.env` vì `verifier` chỉ đọc. Nên dừng consumer trước khi reset.

## Kiểm tra

- PASS với run bình thường.
- Cố ý xóa một dòng `success` hoặc thêm một dòng trùng: phải FAIL và chỉ đúng ID.
- Run rỗng không được tính là PASS.
- Chạy `reset`, `load`, `verify` 3 lần liên tiếp, kết quả như nhau.

## Tiêu chí hoàn thành

- [ ] Chạy được cho cả 2 kịch bản
- [ ] Phát hiện được trường hợp thiếu hoặc trùng
- [ ] Chạy lại nhiều lần cho kết quả nhất quán

## Lỗi thường gặp

- Chỉ so số lượng mà không so tập `event_id`.
- Kiểm tra ngay sau khi publish, khi consumer chưa xử lý xong.
