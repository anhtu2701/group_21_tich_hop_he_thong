# TC3: Thêm subscriber LMS

- Ngày chạy: 2026-12-05 (chạy lại khi review, khoảng 14:17 giờ VN)
- Người chạy: Phương Anh (lần đầu); Tú chạy lại khi review bằng Claude Code. Log và số liệu dưới đây là của lần chạy lại
- Commit: e88a470
- Phiên bản RabbitMQ: 4.4.1

## Bước thực hiện

1. Khởi động `core` và `pubsub` (chưa có LMS), `scripts.reset --yes`.
2. Gửi batch A (`--count 5 --semester 2026-1`) và verify ba service.
3. Ghi `StartedAt` và image của `academic`:
   `docker inspect -f '{{.State.StartedAt}} {{.Image}}' $(docker compose ps -q academic)`
4. `MODE=pubsub docker compose --profile lms up -d --build --no-deps lms`.
5. Ghi lại `StartedAt`, diff của merge T09 (`b97b62f`) và binding.
6. Gửi batch B (`--count 10 --semester 2026-2`), verify bốn service, đối chiếu event ID của hai batch với log LMS.

## Kết quả mong đợi

LMS chỉ nhận sự kiện phát sau khi `lms.enrolled.q` được bind (BR-15). `academic` không khởi động lại; `academic/` và `common/` không đổi khi thêm subscriber.

## Kết quả thực tế

`verify-batch-a.log`:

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

`academic-unchanged.log`:

```text
=== BEFORE LMS ===
2026-12-05T07:16:59Z
2026-12-05T07:16:47.79050916Z sha256:c7eb03077c4eca4c2b97576a5be05e9cab9f89c2a2fb5a422cd1a84ea61e0699
=== AFTER LMS ===
2026-12-05T07:17:12Z
2026-12-05T07:16:47.79050916Z sha256:c7eb03077c4eca4c2b97576a5be05e9cab9f89c2a2fb5a422cd1a84ea61e0699
=== git diff --stat b97b62f^1 b97b62f -- academic common ===
=== git diff --stat b97b62f^1 b97b62f ===
 docker-compose.yml      | 32 ++++++++++++++++++++
 lms/__init__.py         |  0
 lms/handler.py          | 11 +++++++
 lms/worker.py           | 24 +++++++++++++++
 notification/handler.py |  2 +-
 tests/test_lms.py       | 77 +++++++++++++++++++++++++++++++++++++++++++++++++
 6 files changed, 145 insertions(+), 1 deletion(-)
```

`bindings.log`:

```text
source_name	destination_name	routing_key
academic.events	lms.enrolled.q	student.enrolled
academic.events	finance.enrolled.q	student.enrolled
academic.events	notification.enrolled.q	student.enrolled
academic.events	analytics.enrolled.q	student.enrolled
```

`verify-s2.log`:

```text
scenario=s2 expected=10 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=10/10 missing=0 duplicate_success=0
  workers: finance-worker-1=3, finance-worker-2=4, finance-worker-3=3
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

`br15-check.log`:

```text
batch_a_ids=5 found_in_lms_log=0
batch_b_ids=10 found_in_lms_log=10
--- batch A event_id
1d2a3ba6-f367-481d-9687-2f2839db53d6
31b7c6c2-6c62-4c0d-be86-c1dafff47ae0
5dfbe399-d224-4b15-8aff-71bf26908f43
79e7182d-a837-4728-b071-9836cd3f9d6e
e2f3f40e-8dd4-48ad-84c7-16d1ea5faa10
```

`lms-db-count.log`:

```text
+----------------+
| total_lms_rows |
+----------------+
|             10 |
+----------------+
```

## Bằng chứng

- `verify-batch-a.log`, `academic-unchanged.log`, `bindings.log`, `verify-s2.log`, `br15-check.log`, `lms.log`, `lms-db-count.log`
- `bindings.png`: ảnh chụp từ lần chạy đầu của Phương Anh

## Nhận xét

`StartedAt` và image của `academic` giống nhau trước và sau khi thêm LMS. Diff của merge T09 trên `academic/` và `common/` trống. LMS nhận đủ 10 event của batch B, không nhận event nào của batch A, và database LMS có đúng 10 dòng.

## Kết luận: PASS
