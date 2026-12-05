# Chạy theo README trên bản clone mới

- Ngày chạy: 2026-12-05
- Người chạy: Claude Code (theo yêu cầu của Tú)
- Commit: 58936fc (nhánh `feature/THHT-24-readme`)
- Phiên bản: Docker Engine 29.8.0, Compose 5.5.1, Python 3.12.3, RabbitMQ 4.4.1, Ubuntu 24.04

## Phạm vi và giới hạn

Đây **chưa phải** lần chạy trên máy sạch theo plan T18:

- Chạy trên máy đã dùng để phát triển. Bản clone, volume và image của dự án là mới, nhưng image nền và cache build của Docker có sẵn.
- Người chạy cũng là người viết README, nên tiêu chí "người không viết phần đó làm theo được" chưa đạt.
- Chưa chạy trên Windows PowerShell.

Cần một thành viên khác chạy lại trên máy khác và bổ sung kết quả vào file này.

## Khác biệt so với các bước mặc định

- Cổng `8000` đã bị chương trình khác giữ: áp dụng mục "Lỗi thường gặp" trong README, đổi API sang `8010`.
- Dùng `COMPOSE_PROJECT_NAME=thhtclean` để không đụng volume `thht_*` sẵn có.

## TC1: Work Queue

```text
scenario=s1 expected=100 expect_clean=True
[finance] PASS queue=s1.finance.work success=100/100 missing=0 duplicate_success=0
  workers: finance-worker-1=33, finance-worker-2=33, finance-worker-3=34
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=100/100 missing=0 duplicate=0
RESULT: PASS
```

## TC2: Pub/Sub

```text
scenario=s2 expected=20 expect_clean=True
[finance] PASS queue=finance.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: finance-worker-1=7, finance-worker-2=7, finance-worker-3=6
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
  tuition_charges: ok=20/20 missing=0 duplicate=0
[notification] PASS queue=notification.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: notification=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
[analytics] PASS queue=analytics.enrolled.q success=20/20 missing=0 duplicate_success=0
  workers: analytics=20
  stats: redelivered=0 duplicate=0 retry=0 rejected=0 received=0
RESULT: PASS
```

## TC3: Thêm LMS

`docker inspect` của `academic` trước và sau khi thêm LMS:

```text
2026-12-05T08:44:22.638773346Z sha256:d1d1e7f19c17cf2b8fb7dfb36dc039ace92993fc41402a979f02c780680617e0
2026-12-05T08:44:22.638773346Z sha256:d1d1e7f19c17cf2b8fb7dfb36dc039ace92993fc41402a979f02c780680617e0
```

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

## Case lỗi: message sai schema vào DLQ (TC7)

```text
published exchange='' routing_key='finance.enrolled.q' bytes=389 message_id=0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90
message_id=0f4c7a9e-5d2b-4e81-9a63-1c8e4b7d2f90
x-death=[{"count": 1, "reason": "rejected", "queue": "finance.enrolled.q", "time": "2026-12-05 08:44:33+00:00", "exchange": "", "routing-keys": ["finance.enroll
purged finance.enrolled.dlq
```

## Giao diện và Mailpit

```text
"total":20
http://localhost:8010/docs 200
http://localhost:15672 200
http://localhost:8025 200
http://localhost:9090/-/ready 200
http://localhost:3001/api/health 200
"title":"Topic 07 - RabbitMQ queues"
```

## Kết luận: các bước trong README chạy được trên bản clone mới; còn chờ người khác chạy trên máy sạch
