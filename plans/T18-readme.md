# T18. README và chạy trên máy sạch

| | |
|---|---|
| Jira | [THHT-24](https://tuahptit.atlassian.net/browse/THHT-24) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T14](T14-metrics-ung-dung.md) (THHT-20), [T16](T16-test-chuc-nang.md) (THHT-22), [T17](T17-test-loi.md) (THHT-23) |
| Đang chặn | [T19](T19-bao-cao.md) (THHT-25), [T21](T21-tong-duyet.md) (THHT-27) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-24-readme`.

## Mục tiêu

Người khác clone repo và làm theo README là chạy được.

## File sửa

`README.md`, `.env.example`, `Makefile` (nếu thêm lệnh tắt).

## Dàn ý README

1. Giới thiệu và sơ đồ ngắn.
2. Yêu cầu môi trường, kèm phiên bản đã kiểm chứng (Docker, Compose, Python, RabbitMQ).
3. Cài đặt: clone, `.env`, `make up`, `make venv`.
4. Chạy kịch bản (i).
5. Chạy kịch bản (ii).
6. Thêm LMS.
7. Tạo tải và `verify.py`.
8. Test lỗi (liên kết `docs/fault-tests.md`) và DLQ (`docs/dlq-runbook.md`).
9. Management UI, Mailpit, Prometheus, Grafana.
10. Dọn dẹp và reset.
11. Lỗi thường gặp.

Bỏ dòng "Trạng thái: khung repo".

## Chạy trên máy sạch

1. Dùng máy khác hoặc VM chưa có repo, image và volume của dự án.
2. Người chạy là người không viết phần đang kiểm tra.
3. Chỉ làm theo README. Mỗi chỗ phải hỏi hoặc tự đoán là một lỗi tài liệu.
4. Chạy tối thiểu TC1, TC2, TC3 và một case lỗi.
5. Ghi kết quả vào `docs/evidence/clean-run.md`.

Nếu T12 chưa làm, README không nhắc tới outbox như tính năng đã có.

## Kiểm tra

```bash
git ls-files | grep -E '(^|/)\.env$' || echo "khong co .env trong git"
git grep -nIi -E 'password\s*[:=]' -- . ':!*.md' ':!.env.example'
```

Xem lại từng kết quả của lệnh thứ hai; chỉ chấp nhận tham chiếu biến môi trường.

## Tiêu chí hoàn thành

- [ ] Người không viết phần đó làm theo README chạy được
- [ ] Không cần bước thủ công ngoài tài liệu
- [ ] Không commit mật khẩu hoặc dữ liệu cá nhân thật
