# AGENTS.md

Quy tắc bắt buộc cho mọi người và mọi AI agent làm việc trong repo này.

## 1. Dự án

Bài tập lớn Nhập môn Tích hợp hệ thống, **Chủ đề 07: Message Queue và Publish/Subscribe**. Academic phát sự kiện `student.enrolled`.

- Kịch bản (i): một queue, nhiều Finance Worker chia tải.
- Kịch bản (ii): Finance, Notification, Analytics mỗi bên một queue và nhận một bản sao.
- Mở rộng: thêm LMS làm subscriber mà không sửa publisher.

Stack: Python 3.12, `pika`, FastAPI, MySQL 8.4, RabbitMQ 4.4, Mailpit, Docker Compose, Prometheus, Grafana.

Mục tiêu là **chứng minh đúng cơ chế tích hợp**, không phải làm nhiều tính năng.

Tài liệu chuẩn:

| File | Nội dung |
|---|---|
| `docs/design.md` | Bài toán, kiến trúc, sequence diagram, quyết định thiết kế |
| `docs/contracts.md` | Tên exchange, queue, event schema, bảng DB, biến môi trường, giao diện module dùng chung |
| `plans/README.md` | Thứ tự thực hiện và plan từng task |

Khi code, plan và hợp đồng mâu thuẫn nhau: dừng lại, báo cả nhóm, sửa `docs/contracts.md` trong cùng PR.

## 2. Quy tắc không comment trong code (bắt buộc)

**Không viết comment trong code.** Áp dụng cho mọi file mã nguồn và cấu hình: Python (gồm cả docstring), SQL, YAML, Dockerfile, Makefile, shell, `.env.example`, JSON cấu hình có hỗ trợ comment.

Chỉ có 2 ngoại lệ:

1. **Logic quá phức tạp** mà đã đặt tên rõ và tách hàm vẫn không đủ để hiểu.
2. **Cố tình hardcode** một giá trị hoặc hành vi.

Khi dùng ngoại lệ: một comment ngắn, giải thích **vì sao**, không mô tả lại code đang làm gì.

Cấm trong mọi trường hợp:

- Comment tiêu đề phân đoạn, comment đánh số bước.
- Code bị comment lại. Xóa đi, Git đã lưu lịch sử.
- `TODO`, `FIXME`. Tạo task trên Jira.
- Comment kiểu ghi chú của AI, ghi tên tác giả, ghi lịch sử sửa.

Giải thích thiết kế viết trong `docs/` hoặc mô tả PR. Shebang không tính là comment. File Markdown không thuộc quy tắc này.

## 3. Quy tắc nghiệp vụ

Đề bài không quy định chi tiết nghiệp vụ. Các quy tắc dưới đây do nhóm đặt ra, đã chốt ở THHT-7.

### Academic

- BR-01: Academic là nguồn dữ liệu gốc của sinh viên, học phần và đăng ký.
- BR-02: Yêu cầu đăng ký chỉ gồm `student_id`, `course_code`, `semester`. Họ tên, email, số tín chỉ lấy từ DB Academic, không nhận từ client.
- BR-03: Sinh viên hoặc học phần không tồn tại thì từ chối (HTTP 404), không phát sự kiện.
- BR-04: Một sinh viên không được đăng ký trùng một học phần trong cùng học kỳ (HTTP 409), không phát sự kiện.
- BR-05: `semester` có dạng `YYYY-N`, `N` từ 1 đến 3. Dữ liệu sai định dạng bị từ chối (HTTP 422).
- BR-06: Chỉ phát `student.enrolled` sau khi bản ghi đăng ký đã commit.
- BR-07: Mỗi đăng ký thành công sinh đúng một `event_id`. Gửi lại phải giữ nguyên `event_id`.
- BR-08: Với `OUTBOX_ENABLED=false`, phát sự kiện thất bại thì ghi `failed` và trả HTTP 503. Với `OUTBOX_ENABLED=true`, trả HTTP 201 sau khi đăng ký, sự kiện `pending` và outbox cùng commit. Relay gửi lại khi lỗi và chỉ ghi `published` sau khi broker xác nhận.

### Finance

- BR-09: Finance tự tính học phí: `amount = credits * TUITION_PER_CREDIT`. Sự kiện không chứa số tiền.
- BR-10: Khoản học phí mới có trạng thái `UNPAID`. Tạo khoản phí không có nghĩa là đã thanh toán.
- BR-11: Một `event_id` chỉ được tạo tối đa một khoản học phí.

### Notification, Analytics, LMS

- BR-12: Notification chỉ gửi mail qua Mailpit, nội dung là xác nhận đăng ký, không báo đã thanh toán.
- BR-13: Analytics đếm lượt đăng ký theo `course_code` và `semester`, mỗi `event_id` đếm tối đa một lần.
- BR-14: LMS ghi sinh viên vào lớp theo bộ `student_id`, `course_code`, `semester`, không tạo bản ghi trùng.
- BR-15: LMS chỉ nhận sự kiện phát sau khi queue của nó đã tồn tại. Không backfill.

### Dữ liệu

- BR-16: Chỉ dùng dữ liệu giả lập. Email có đuôi `@example.test`. Không dùng dữ liệu cá nhân thật.

## 4. Quy tắc tích hợp

- Mỗi service chỉ đọc, ghi database của chính nó. Không service nào gọi API hoặc truy vấn DB của service khác để xử lý sự kiện. Ngoại lệ duy nhất: script kiểm thử dùng user `verifier` chỉ có quyền đọc.
- Publisher chỉ khai báo exchange. Mỗi consumer tự khai báo queue, DLQ và binding của mình.
- Tên queue của từng service khai báo trong thư mục của service đó, không khai báo danh sách tập trung trong `common/`.
- Thêm subscriber mới không được sửa `academic/` và `common/`.
- Mọi queue chính và DLQ là quorum queue, durable. Message persistent.
- Publisher bật publisher confirms và `mandatory=True`.
- Consumer dùng manual ack, `prefetch=1`. Chỉ ack sau khi commit DB.
- Lỗi tạm thời: `basic_reject(requeue=True)`. Không dùng `basic_nack(requeue=True)` vì từ RabbitMQ 4.3 nó không tăng delivery-count.
- Lỗi không khắc phục được: `basic_reject(requeue=False)`.
- Retry phải có giới hạn, hết giới hạn thì vào DLQ.
- Hệ thống là **at-least-once + consumer idempotent**. Không viết hoặc nói là exactly-once.
- Không dùng `event_id` làm label Prometheus.

## 5. Quy tắc code

- Python 3.12, có type hint cho tham số và giá trị trả về.
- Tên biến, hàm, file bằng tiếng Anh; `snake_case` cho hàm và biến, `PascalCase` cho class.
- Hàm ngắn, một nhiệm vụ. Đặt tên đủ rõ để không cần comment.
- Cấu hình đọc từ biến môi trường. Không hardcode host, mật khẩu, đơn giá.
- SQL dùng tham số (`%s`), không ghép chuỗi từ dữ liệu đầu vào.
- Không dùng `except Exception: pass`. Mọi lỗi phải được log hoặc ném tiếp.
- Thời gian lưu và log theo UTC.
- Log ra stdout theo định dạng trong `docs/contracts.md`.
- Chỉ thêm thư viện khi thật cần, ghim phiên bản trong `requirements.txt`.
- Không thêm tính năng, lớp trừu tượng hoặc hạ tầng ngoài phạm vi task.

## 6. Git và Jira

- Nhánh: `feature/THHT-<số>-<mô-tả-ngắn>`, ví dụ `feature/THHT-11-academic-publisher`.
- Commit: `THHT-<số>: <short description>`, viết bằng **tiếng Anh**, ví dụ `THHT-11: add academic enrollment publisher`. Tiêu đề PR theo cùng quy tắc.
- Mỗi task một PR vào `main`, có ít nhất một thành viên khác review.
- Không push thẳng vào `main`, trừ commit khởi tạo repo.
- Không commit `.env`, mật khẩu thật, thư mục `artifacts/`.
- Chỉ bắt đầu task khi các task chặn nó đã merge. Ngoại lệ: bản nháp báo cáo (T19).
- Cập nhật trạng thái trên Jira: To Do, In Progress, Done.

## 7. Điều kiện hoàn thành chung

- [ ] Đạt mọi tiêu chí trong plan của task.
- [ ] Đã chạy thật các lệnh kiểm tra trong plan, ghi kết quả vào mô tả PR.
- [ ] Không có comment trái quy tắc ở mục 2.
- [ ] Không có secret trong diff.
- [ ] README hoặc `docs/` được cập nhật khi cách chạy thay đổi.
- [ ] Người làm giải thích được code của mình.

## 8. Quy tắc riêng cho AI agent

- Đọc `AGENTS.md`, `docs/contracts.md` và plan của task trước khi sửa file.
- Chỉ làm đúng phạm vi task được giao.
- Không tự đổi tên exchange, queue, bảng, biến môi trường trong hợp đồng.
- Không báo test đã pass nếu chưa chạy. Không bịa log, ảnh, số liệu kiểm thử.
- Tham số RabbitMQ trong plan phải được kiểm chứng trên broker đang chạy. Nếu hành vi thực tế khác tài liệu, báo cho người dùng.
