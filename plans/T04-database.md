# T04. Database và dữ liệu giả lập

| | |
|---|---|
| Jira | [THHT-10](https://tuahptit.atlassian.net/browse/THHT-10) |
| Ước lượng | 2 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T01](T01-thiet-ke.md) (THHT-7) |
| Đang chặn | [T05](T05-academic-publisher.md) (THHT-11), [T06](T06-finance-worker.md) (THHT-12), [T07](T07-notification.md) (THHT-13), [T08](T08-analytics.md) (THHT-14) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-10-database`.

## Mục tiêu

Từ DB trống, có đủ database, user, bảng và dữ liệu giả lập.

## File tạo

```text
infra/mysql/init/01-users.sh
infra/mysql/init/02-schema.sql
infra/mysql/init/03-seed.sql
```

Xóa `infra/mysql/init/.gitkeep`.

## Các bước

1. `01-users.sh`: tạo 5 database, 5 user service và user `verifier`, mật khẩu lấy từ biến môi trường của container `mysql` (T02 hoặc task này truyền vào Compose).
   ```bash
   #!/bin/bash
   set -euo pipefail

   create_service_db() {
     MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot <<SQL
   CREATE DATABASE IF NOT EXISTS ${1}_db CHARACTER SET utf8mb4;
   CREATE USER IF NOT EXISTS '${1}_user'@'%' IDENTIFIED BY '${2}';
   GRANT SELECT, INSERT, UPDATE, DELETE ON ${1}_db.* TO '${1}_user'@'%';
   GRANT SELECT ON ${1}_db.* TO 'verifier'@'%';
   SQL
   }
   ```
   Tạo user `verifier` trước khi gọi hàm cho `academic`, `finance`, `notification`, `analytics`, `lms`.
2. `02-schema.sql`: tạo bảng đúng mục 5 của hợp đồng. `delivery_log` và `processed_events` có trong cả 4 database consumer. Thêm index `delivery_log(event_id, status)`.
3. `03-seed.sql`: trong `academic_db`
   - 20 sinh viên `SV001` đến `SV020`, tên `Sinh vien gia lap NNN`, email `svNNN@example.test`.
   - 10 học phần `INT0001` đến `INT0010`, số tín chỉ 2 đến 4.
   - 20 × 10 cho 200 cặp đăng ký khác nhau mỗi học kỳ, đủ cho TC1 (100 event).
4. Tạo cả `lms_db` ngay từ đầu để T09 chỉ phải thêm service.
5. Truyền biến mật khẩu vào service `mysql` trong Compose nếu T02 chưa làm.

Script init chỉ chạy khi volume MySQL trống. Sau khi sửa script phải `make reset`, lệnh này xóa cả dữ liệu RabbitMQ.

## Kiểm tra

```bash
make reset
make up
set -a; . ./.env; set +a
docker compose exec -e MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql mysql -uroot -e "SHOW DATABASES; SELECT COUNT(*) FROM academic_db.students; SELECT COUNT(*) FROM academic_db.courses;"
docker compose exec -e MYSQL_PWD="$FINANCE_DB_PASSWORD" mysql mysql -ufinance_user -e "SELECT * FROM academic_db.students LIMIT 1;"
```

Lệnh cuối **phải bị từ chối quyền**. Kiểm tra thêm `verifier` đọc được nhưng không ghi được.

## Tiêu chí hoàn thành

- [ ] Chạy từ DB trống là có đủ database, user, bảng
- [ ] Có 20 sinh viên và 10 học phần giả lập
- [ ] User của service này không truy cập được database của service khác
- [ ] Không có dữ liệu cá nhân thật, không có mật khẩu viết trong script

## Lỗi thường gặp

- File `.sh` có kết thúc dòng CRLF nên không chạy.
- Sửa schema nhưng không reset volume nên bảng không đổi.
- Đặt `UNIQUE` cho `tuition_charges.event_id`, làm mất ý nghĩa kiểm chứng idempotency.

## Bàn giao

Báo người làm T05 đến T08 thông tin kết nối: host `mysql`, port `3306` trong Compose; `localhost:3307` từ máy host.
