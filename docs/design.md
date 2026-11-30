# Thiết kế tích hợp

Chủ đề 07: Message Queue và Publish/Subscribe. Tài liệu này mô tả **vì sao** và **luồng chạy**. Tên, định dạng và giao diện cụ thể nằm ở [contracts.md](contracts.md); quy tắc nghiệp vụ ở [AGENTS.md](../AGENTS.md).

Đây là thiết kế đích. Hành vi của broker nêu ở đây được lấy từ tài liệu RabbitMQ và **chưa được kiểm chứng trên broker đang chạy**.

## 1. Bài toán

Khi sinh viên đăng ký học phần, nhiều hệ thống cần phản ứng: Finance ghi khoản học phí, Notification gửi mail xác nhận, Analytics cập nhật thống kê. Sau này có thể thêm hệ thống khác, ví dụ LMS.

Nếu Academic gọi trực tiếp API của từng hệ thống:

| Vấn đề | Hệ quả |
|---|---|
| Phụ thuộc thời gian chạy | Một hệ thống ngừng thì lời gọi lỗi, Academic phải tự thử lại hoặc bỏ qua |
| Phụ thuộc danh sách đích | Thêm hệ thống mới phải sửa và triển khai lại Academic |
| Thời gian phản hồi cộng dồn | Người đăng ký phải chờ cả những việc không cần làm ngay |
| Tải dồn dập | Nơi nhận phải xử lý kịp tốc độ nơi gửi |

Giải pháp: Academic phát **sự kiện** `student.enrolled` vào message broker. Sự kiện thông báo một việc đã xảy ra, không ra lệnh cho hệ thống nào.

## 2. Thành phần

| Thành phần | Vai trò | Dữ liệu sở hữu |
|---|---|---|
| Academic | Producer (publisher) | `academic_db` |
| RabbitMQ | Broker: exchange, queue, DLQ | message đang chờ |
| Finance Worker (3 instance) | Consumer, chia việc | `finance_db` |
| Notification | Consumer, gửi mail qua Mailpit | `notification_db` |
| Analytics | Consumer, thống kê | `analytics_db` |
| LMS | Consumer thêm sau | `lms_db` |

**Message channel** là đường truyền sự kiện giữa producer và consumer. Với RabbitMQ, kênh này gồm exchange, binding và queue. Nó khác với "channel" của AMQP, là phiên làm việc bên trong một kết nối.

## 3. Kiến trúc

### 3.1. Kịch bản (i): Work Queue

```mermaid
flowchart LR
    client([Client]) -->|POST /enrollments| academic[Academic API]
    academic --> adb[(academic_db)]
    academic -->|publish| dx{{default exchange}}
    dx -->|routing key s1.finance.work| q[[s1.finance.work]]
    q --> w1[finance-worker-1]
    q --> w2[finance-worker-2]
    q --> w3[finance-worker-3]
    w1 --> fdb[(finance_db)]
    w2 --> fdb
    w3 --> fdb
    q -.->|dead-letter| dlx{{academic.dlx}}
    dlx -.-> dlq[[s1.finance.work.dlq]]
```

Ba worker cùng đọc một queue. Mỗi lần giao, broker đưa message cho một worker. Khi xử lý thành công và ack, message bị xóa. Nếu worker chết trước khi ack, message được giao lại, có thể cho worker khác.

### 3.2. Kịch bản (ii): Publish/Subscribe

```mermaid
flowchart LR
    client([Client]) -->|POST /enrollments| academic[Academic API]
    academic --> adb[(academic_db)]
    academic -->|publish student.enrolled| ex{{academic.events<br/>topic}}
    ex --> fq[[finance.enrolled.q]]
    ex --> nq[[notification.enrolled.q]]
    ex --> aq[[analytics.enrolled.q]]
    ex -.->|thêm sau| lq[[lms.enrolled.q]]
    fq --> fw[finance-worker-1..3]
    nq --> ns[Notification]
    aq --> an[Analytics]
    lq -.-> lms[LMS]
    fw --> fdb[(finance_db)]
    ns --> ndb[(notification_db)]
    ns --> mail[Mailpit]
    an --> andb[(analytics_db)]
    lms -.-> ldb[(lms_db)]
```

Mỗi queue có binding riêng nên nhận **một bản sao** của sự kiện. Finance kết hợp cả hai mô hình: nhận bản sao như một subscriber, rồi 3 worker chia nhau xử lý bản sao đó.

Mỗi queue chính có DLQ riêng qua `academic.dlx`. Sơ đồ trên lược bỏ phần này cho dễ đọc, xem bảng ở mục 2 của hợp đồng.

### 3.3. Ai khai báo gì

| Đối tượng | Bên khai báo |
|---|---|
| `academic.events` | Publisher và consumer Pub/Sub, cùng tham số |
| `academic.dlx`, queue chính, DLQ, binding | Consumer sở hữu queue đó |

Publisher không biết subscriber nào tồn tại. Vì vậy thêm LMS chỉ cần LMS tự khai báo queue và binding.

Hệ quả: queue chưa tồn tại thì không nhận được gì. Consumer phải chạy ít nhất một lần trước khi publish, và subscriber mới không nhận sự kiện cũ.

## 4. Luồng thành công

### 4.1. Phát sự kiện

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant A as Academic
    participant D as academic_db
    participant B as RabbitMQ
    C->>A: POST /enrollments
    A->>D: kiểm tra sinh viên và học phần
    A->>D: lưu enrollments và published_events (pending)
    D-->>A: commit
    A->>B: publish persistent, mandatory
    B-->>A: publisher confirm
    A->>D: published_events = published
    A-->>C: 201 enrollment_id, event_id
```

Ở kịch bản (i), message đi qua default exchange vào `s1.finance.work`. Ở kịch bản (ii), message đi vào `academic.events`.

Publisher confirm chỉ cho biết broker đã nhận trách nhiệm với message. Nó **không** cho biết consumer đã xử lý.

### 4.2. Nhận và xử lý

```mermaid
sequenceDiagram
    autonumber
    participant Q as Queue
    participant W as Consumer
    participant D as DB của service
    Q->>W: deliver, manual ack, prefetch 1
    W->>D: delivery_log = received, commit
    W->>W: kiểm tra schema
    W->>D: BEGIN
    W->>D: ghi processed_events
    W->>D: ghi dữ liệu nghiệp vụ
    W->>D: delivery_log = success
    W->>D: COMMIT
    W->>Q: basic_ack
```

Thứ tự bắt buộc: commit DB rồi mới ack.

## 5. Luồng lỗi

### 5.1. Lỗi tạm thời: retry rồi vào DLQ

```mermaid
sequenceDiagram
    autonumber
    participant Q as Queue chính
    participant W as Consumer
    participant X as academic.dlx
    participant L as DLQ
    loop mỗi lần giao còn trong giới hạn
        Q->>W: deliver
        W->>W: xử lý gặp TransientError, rollback
        W->>Q: basic_reject requeue=true
        Note over Q: chờ delayed retry
    end
    Q->>X: vượt delivery limit
    X->>L: routing key là tên queue chính
```

Với `x-delivery-limit=3`, kỳ vọng tối đa 4 lần giao, độ trễ tăng dần. Nếu một lần thử lại thành công thì luồng kết thúc như mục 4.2.

Dòng `delivery_log` của lần giao cuối vẫn mang trạng thái `retry`. Việc message vào DLQ được xác nhận trên broker.

Dùng `basic_reject`, không dùng `basic_nack` để requeue: từ RabbitMQ 4.3, `nack` không làm tăng delivery-count nên giới hạn không có tác dụng.

### 5.2. Lỗi không khắc phục được

```mermaid
sequenceDiagram
    autonumber
    participant Q as Queue chính
    participant W as Consumer
    participant L as DLQ
    Q->>W: deliver
    W->>W: sai schema hoặc PermanentError
    W->>Q: basic_reject requeue=false
    Q->>L: dead-letter qua academic.dlx
```

Thử lại không sửa được dữ liệu sai nên message vào DLQ ngay.

### 5.3. Worker chết sau commit, trước ack

```mermaid
sequenceDiagram
    autonumber
    participant Q as Queue
    participant W1 as Worker 1
    participant D as DB
    participant W2 as Worker 2
    Q->>W1: deliver
    W1->>D: commit nghiệp vụ và processed_events
    Note over W1: chết trước khi ack
    Q->>W2: giao lại, redelivered=true
    W2->>D: ghi processed_events
    D-->>W2: trùng khóa chính
    W2->>D: rollback, delivery_log = duplicate
    W2->>Q: basic_ack
```

Broker không biết DB đã commit nên giao lại. Hệ thống là **at-least-once + consumer idempotent**, không phải exactly-once.

Giới hạn: gửi mail nằm ngoài transaction DB. Notification chết sau khi gửi mail và trước khi commit thì mail có thể được gửi lần nữa.

### 5.4. Publish thất bại

Đăng ký đã commit nhưng broker không nhận hoặc message không định tuyến được: Academic ghi `failed` và trả 503. Sự kiện không tự được gửi lại. Transactional Outbox (task tùy chọn) giải quyết khoảng hở này.

`mandatory` chỉ báo lỗi khi **không queue nào** nhận được. Nếu thiếu một trong nhiều subscriber, publisher không biết.

## 6. Quyết định thiết kế

| Quyết định | Lý do | Đánh đổi |
|---|---|---|
| RabbitMQ | Có sẵn work queue, định tuyến qua exchange, ack theo từng message, DLQ | Message đã ack bị xóa, không đọc lại được từ queue |
| Topic exchange | Sau này thêm loại sự kiện và lọc theo routing key | Với một loại sự kiện, direct hoặc fanout cũng đủ |
| Quorum queue | Có giới hạn số lần giao, delayed retry, dữ liệu bền | Một node thì không có high availability; không hỗ trợ global QoS |
| DLX kiểu direct, routing key riêng | Lỗi của service nào vào đúng DLQ của service đó | Phải cấu hình routing key cho từng queue |
| `prefetch=1` | Worker chậm không giữ trước nhiều message | Thông lượng thấp hơn |
| Sự kiện mang đủ dữ liệu cần dùng | Consumer không phải gọi ngược Academic | Dữ liệu trong sự kiện là bản chụp tại thời điểm đăng ký, có email sinh viên |
| Không đưa số tiền vào sự kiện | Finance sở hữu quy tắc tính học phí | Finance cần cấu hình đơn giá riêng |
| Mỗi service một database | Tích hợp chỉ qua sự kiện | Không join được giữa các service |

Kafka giữ lại log và cho đọc lại, phù hợp khi cần phát lại sự kiện cũ hoặc thông lượng rất lớn. Redis cũng có thể làm hàng đợi và Pub/Sub, nhưng Pub/Sub cơ bản của Redis không lưu message cho subscriber đang ngừng. Phần so sánh chi tiết, có trích nguồn, thuộc báo cáo.

Đánh đổi chung khi tích hợp qua broker:

- Nhất quán cuối cùng: sau khi API trả 201, các service khác có thể chưa xử lý xong.
- Message có thể được giao hơn một lần.
- Không đảm bảo thứ tự xử lý khi có nhiều worker hoặc có retry.
- Thêm một hạ tầng phải vận hành và giám sát.
- Lỗi khó lần theo hơn, cần `event_id` xuyên suốt log.
- Event schema trở thành hợp đồng giữa các bên, đổi phải có version.

## 7. Truy vết

Mỗi lần nhận được ghi vào `delivery_log` và stdout, kể cả lần lỗi.

| Trường theo yêu cầu | `delivery_log` | Log stdout |
|---|---|---|
| `event_id`, `service`, `worker_id`, `redelivered`, `delivery_count`, `status` | có | có |
| `received_at`, `processed_at` | có | không, stdout dùng `ts` của dòng log |

## 8. Cấu trúc repo và cách làm việc

```text
common/         dùng chung: cấu hình, log, schema, kết nối, vòng lặp consumer
academic/       API và publisher
finance/        worker
notification/   subscriber gửi mail
analytics/      subscriber thống kê
lms/            subscriber thêm sau
scripts/        tạo tải, đối chiếu, reset, DLQ
infra/          Dockerfile, khởi tạo MySQL, cấu hình RabbitMQ
monitoring/     Prometheus, Grafana
docs/           thiết kế, hợp đồng, minh chứng
plans/          kế hoạch từng task
```

Quy ước nhánh, commit và review: mục 6 của [AGENTS.md](../AGENTS.md).
