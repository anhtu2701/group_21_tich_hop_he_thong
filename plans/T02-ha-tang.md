# T02. Repo và Docker Compose cho hạ tầng

| | |
|---|---|
| Jira | [THHT-8](https://tuahptit.atlassian.net/browse/THHT-8) |
| Ước lượng | 3 SP |
| Ưu tiên | High |
| Bị chặn bởi | [T01](T01-thiet-ke.md) (THHT-7) |
| Đang chặn | [T05](T05-academic-publisher.md) (THHT-11), [T06](T06-finance-worker.md) (THHT-12), [T07](T07-notification.md) (THHT-13), [T08](T08-analytics.md) (THHT-14), [T13](T13-prometheus-grafana.md) (THHT-19) |

Trước khi làm: đọc [AGENTS.md](../AGENTS.md) và [hợp đồng chung](../docs/contracts.md). Nhánh: `feature/THHT-8-ha-tang`.

## Mục tiêu

Một lệnh dựng được hạ tầng, và có sẵn khuôn để các task sau thêm service.

## Đã có sẵn trong khung repo

`docker-compose.yml` (rabbitmq, mysql, mailpit), `.env.example`, `Makefile`, `.gitignore`, cấu trúc thư mục. Khung này mới được kiểm tra cú pháp bằng `docker compose config`, **chưa chạy container thật**.

## File tạo hoặc sửa

- `infra/python.Dockerfile` (mới)
- `docker-compose.yml`
- `.env.example`, `Makefile`, `README.md` nếu cần

## Các bước

1. Chạy `make up`, rồi `make ps`. Cả 3 service phải chạy; rabbitmq và mysql ở trạng thái healthy.
2. Kiểm tra image `rabbitmq:4.4-management` và `axllent/mailpit:v1.34` tải được. Ghi phiên bản broker thực tế:
   ```bash
   docker compose exec rabbitmq rabbitmqctl version
   ```
3. Tạo Dockerfile dùng chung:
   ```dockerfile
   FROM python:3.12-slim
   WORKDIR /app
   ENV PYTHONUNBUFFERED=1
   COPY requirements.txt .
   RUN pip install --no-cache-dir -r requirements.txt
   ARG SERVICE
   COPY common ./common
   COPY ${SERVICE} ./${SERVICE}
   ```
4. Thêm khối dùng chung ở đầu `docker-compose.yml`:
   ```yaml
   x-python: &python
     depends_on:
       rabbitmq:
         condition: service_healthy
       mysql:
         condition: service_healthy

   x-rabbit-env: &rabbit-env
     RABBITMQ_HOST: rabbitmq
     RABBITMQ_PORT: "5672"
     RABBITMQ_USER: ${RABBITMQ_USER:?}
     RABBITMQ_PASSWORD: ${RABBITMQ_PASSWORD:?}
   ```
   Chưa thêm service ứng dụng khi chưa có code. T05 đến T09 tự thêm service của mình theo mẫu:
   ```yaml
   finance-worker-1:
     <<: *python
     profiles: ["core"]
     build:
       context: .
       dockerfile: infra/python.Dockerfile
       args:
         SERVICE: finance
     command: ["python", "-m", "finance.worker"]
     restart: "no"
     environment:
       <<: *rabbit-env
       CONSUME_MODE: ${MODE:-pubsub}
       WORKER_ID: finance-worker-1
   ```
5. Truyền mật khẩu DB vào service `mysql` để script init của T04 dùng:
   `ACADEMIC_DB_PASSWORD`, `FINANCE_DB_PASSWORD`, `NOTIFICATION_DB_PASSWORD`, `ANALYTICS_DB_PASSWORD`, `LMS_DB_PASSWORD`, `VERIFIER_DB_PASSWORD`.
6. Kiểm tra dữ liệu bền vững bằng queue và message thử.

## Kiểm tra

```bash
make config
make up
curl -s -u "$RABBITMQ_USER:$RABBITMQ_PASSWORD" http://localhost:15672/api/overview
curl -s http://localhost:8025/api/v1/info
```

Kiểm tra bền vững:

1. Trên Management UI, tạo quorum queue `tmp.durable`, publish 1 message persistent qua default exchange.
2. `docker compose up -d --force-recreate rabbitmq`
3. Queue và message vẫn còn. Xóa `tmp.durable` sau khi xong.

Chạy `set -a; . ./.env; set +a` trước các lệnh cần biến môi trường.

## Tiêu chí hoàn thành

- [ ] `make up` chạy được RabbitMQ, MySQL, Mailpit
- [ ] Mở được Management UI và giao diện Mailpit
- [ ] Tạo lại container RabbitMQ thì queue và message vẫn còn
- [ ] Có Dockerfile và mẫu khai báo service cho các task sau

## Lỗi thường gặp

- Bỏ `hostname: rabbitmq`: tên node đổi theo container, broker không đọc lại dữ liệu cũ.
- Cổng 5672, 3307, 8025 đã bị chiếm trên máy.
- Đổi mật khẩu trong `.env` sau khi volume đã tạo: mật khẩu cũ vẫn còn. Dùng `make reset` nếu chấp nhận mất dữ liệu.

## Bàn giao

Báo phiên bản RabbitMQ thực tế cho người làm T03 và T11.
