# TC3: Thêm subscriber LMS

- Ngày chạy: 2026-12-05 (giờ VN; log UTC từ 2026-12-04T17:42:31.856727314Z đến 2026-12-04T17:54:57.323Z)
- Người chạy: Phương Anh
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4 (`rabbitmq:4.4-management`)

## Bước thực hiện

1. Gửi batch A và kiểm tra ba subscriber hiện có trước khi thêm LMS.
2. Khởi động riêng LMS bằng profile `lms` với `--no-deps`, rồi kiểm tra binding mới trên `academic.events`.
3. Gửi batch B, chạy verify cho cả bốn service và đối chiếu log LMS với số dòng trong database LMS.
4. So sánh `StartedAt` của container `academic` trước/sau và đối chiếu kết quả `git diff --stat` trong `academic-unchanged.log`.

## Kết quả mong đợi

LMS nhận các sự kiện được phát sau khi queue `lms.enrolled.q` đã được bind, không nhận lại batch A. Container `academic` không khởi động lại và mã nguồn `academic/` cùng `common/` không thay đổi khi thêm subscriber.

## Kết quả thực tế

Output nguyên văn từ `verify-batch-a.log`:

```text
scenario=s2 expected=5 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=5/5 missing=0 duplicate_success=0
  workers: finance-worker-1=2, finance-worker-2=1, finance-worker-3=2
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=5/5 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=5/5 missing=0 duplicate_success=0
  workers: notification=5
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=5/5 missing=0 duplicate_success=0
  workers: analytics=5
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

Output nguyên văn từ `verify-s2.log` sau khi LMS được thêm:

```text
scenario=s2 expected=10 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: finance-worker-1=3, finance-worker-2=3, finance-worker-3=4
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=10/10 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: notification=10
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: analytics=10
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[lms] PASS queue=lms.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: lms=10
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

`lms-db-count.log`:

```text
total_lms_rows
15
```

Trích đoạn nguyên văn từ `lms.log` cho 10 event của lượt mới nhất:

```text
lms-1  | {"ts": "2026-12-04T17:54:38.108Z", "event_id": "ba4285d4-febd-47ab-af0b-cc13c4156615", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:40.247Z", "event_id": "44f08933-9a40-4d36-bcb9-b6c76fb6b883", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:42.361Z", "event_id": "35d15945-5320-4bb8-944f-77f2be8646ed", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:44.529Z", "event_id": "cd8412ed-dab3-4f14-bda3-33aacd0ea906", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:46.677Z", "event_id": "21a84561-fb0d-446b-9871-beaf2368886c", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:48.816Z", "event_id": "90e81acb-eef1-4a6c-ae5f-411c64d610c4", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:50.924Z", "event_id": "05fdb64b-252b-4641-8a84-9269a48c1b6c", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:53.067Z", "event_id": "d45d0fee-90a5-477b-9c26-60ccc037a049", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:55.199Z", "event_id": "baf34d85-1d76-46e4-9f31-7085437d6d12", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
lms-1  | {"ts": "2026-12-04T17:54:57.323Z", "event_id": "1f6262ee-b95b-40a9-b777-5a2843b0e7b2", "service": "lms", "worker_id": "lms", "queue": "lms.enrolled.q", "redelivered": false, "delivery_count": 0, "status": "success", "error": null}
```

Hai dòng `StartedAt`/image theo thứ tự before/after, tiếp theo là phần file list trong output `git show --first-parent --stat`, trích nguyên văn từ `academic-unchanged.log`:

```text
2026-12-04T17:42:31.856727314Z sha256:074de98987b1545cb41f60c830518f81676aa8be2e32a78c617e60a205d0e6c0
2026-12-04T17:42:31.856727314Z sha256:074de98987b1545cb41f60c830518f81676aa8be2e32a78c617e60a205d0e6c0
commit b97b62fabd695cf0f8124bb3783faeea93def6c5
Merge: 703b759 1f858d0
 docker-compose.yml      | 32 ++++++++++++++++++++
 lms/__init__.py         |  0
 lms/handler.py          | 11 +++++++
 lms/worker.py           | 24 +++++++++++++++
 notification/handler.py |  2 +-
 tests/test_lms.py       | 77 +++++++++++++++++++++++++++++++++++++++++++++++++
 6 files changed, 145 insertions(+), 1 deletion(-)
```

`academic-unchanged.log` ghi heading `DIFF STAT ON academic/ AND common/` và không có dòng diff trước heading kế tiếp `FILES CHANGED`. Phần stat của merge commit `b97b62f` liệt kê sáu file; không có file nào thuộc `academic/` hoặc `common/`. Ảnh `bindings.png` hiển thị `lms.enrolled.q` được bind vào `academic.events` với routing key `student.enrolled`. Log `lms.log` ghi nhận các event được giao đến queue LMS; lượt mới nhất tương ứng với 10 sự kiện đã verify thành công. Artifact `run-20261204T175457Z.json` ghi 10 event và `failures: []`. Các artifact cũ `run-20261204T174839Z.json` và `run-20261204T175333Z.json` có submission thất bại với HTTP 409 do đăng ký trùng; chúng không phải kết quả của lượt 10 event thành công ở artifact mới nhất.

## Bằng chứng

- `bindings.png`
- `academic-unchanged.log`
- `verify-batch-a.log`
- `verify-s2.log`
- `lms-db-count.log`
- `lms.log`

## Nhận xét

`academic-unchanged.log` ghi nhận `StartedAt` và image hash của container `academic` trước/sau giống nhau. Diff stat giới hạn trong `academic/` và `common/` trống; file list của merge commit T09 cũng không có thay đổi trong hai thư mục này. Đây là bằng chứng container không bị khởi động lại và mã nguồn publisher/module dùng chung không đổi khi thêm LMS bằng `--no-deps`.

Batch A được verify thành công trên ba service trước khi thêm LMS. Sau khi queue `lms.enrolled.q` được bind, ảnh binding và `verify-s2.log` cho thấy LMS xử lý thành công 10/10 sự kiện batch B. So sánh các event ID trong artifact batch A `run-20261204T174512Z.json` với các ID trong `lms.log` không thấy ID batch A được LMS nhận; điều này phù hợp với BR-15: queue mới không nhận lại sự kiện đã phát trước khi bind. Tổng `15` dòng trong LMS database bao gồm các lượt được ghi trong `lms.log`, không tự nó chứng minh số lượng riêng của batch B.

## Kết luận: PASS
