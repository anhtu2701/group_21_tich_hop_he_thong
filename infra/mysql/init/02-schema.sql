USE academic_db;

CREATE TABLE students (
  student_id VARCHAR(10) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(120) NOT NULL,
  PRIMARY KEY (student_id),
  UNIQUE KEY uq_students_email (email)
);

CREATE TABLE courses (
  course_code VARCHAR(10) NOT NULL,
  course_name VARCHAR(150) NOT NULL,
  credits TINYINT NOT NULL,
  PRIMARY KEY (course_code)
);

CREATE TABLE enrollments (
  enrollment_id VARCHAR(16) NOT NULL,
  student_id VARCHAR(10) NOT NULL,
  course_code VARCHAR(10) NOT NULL,
  semester CHAR(6) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  PRIMARY KEY (enrollment_id),
  UNIQUE KEY uq_enrollments_student_course_semester (student_id, course_code, semester),
  CONSTRAINT fk_enrollments_student FOREIGN KEY (student_id) REFERENCES students (student_id),
  CONSTRAINT fk_enrollments_course FOREIGN KEY (course_code) REFERENCES courses (course_code)
);

CREATE TABLE published_events (
  event_id CHAR(36) NOT NULL,
  enrollment_id VARCHAR(16) NOT NULL,
  mode VARCHAR(16) NOT NULL,
  payload JSON NOT NULL,
  status VARCHAR(16) NOT NULL,
  error TEXT NULL,
  created_at DATETIME(3) NOT NULL,
  published_at DATETIME(3) NULL,
  PRIMARY KEY (event_id)
);

USE finance_db;

CREATE TABLE delivery_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id VARCHAR(64) NULL,
  service VARCHAR(32) NOT NULL,
  worker_id VARCHAR(64) NOT NULL,
  queue_name VARCHAR(64) NOT NULL,
  redelivered BOOLEAN NOT NULL,
  delivery_count INT NOT NULL,
  status VARCHAR(16) NOT NULL,
  error TEXT NULL,
  received_at DATETIME(3) NOT NULL,
  processed_at DATETIME(3) NULL,
  PRIMARY KEY (id),
  INDEX idx_delivery_log_event_id_status (event_id, status)
);

CREATE TABLE processed_events (
  consumer_name VARCHAR(32) NOT NULL,
  event_id CHAR(36) NOT NULL,
  processed_at DATETIME(3) NOT NULL,
  PRIMARY KEY (consumer_name, event_id)
);

CREATE TABLE tuition_charges (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id CHAR(36) NOT NULL,
  enrollment_id VARCHAR(16) NOT NULL,
  student_id VARCHAR(10) NOT NULL,
  course_code VARCHAR(10) NOT NULL,
  semester CHAR(6) NOT NULL,
  credits TINYINT NOT NULL,
  unit_price DECIMAL(12, 0) NOT NULL,
  amount DECIMAL(12, 0) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'UNPAID',
  created_at DATETIME(3) NOT NULL,
  PRIMARY KEY (id)
);

USE notification_db;

CREATE TABLE delivery_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id VARCHAR(64) NULL,
  service VARCHAR(32) NOT NULL,
  worker_id VARCHAR(64) NOT NULL,
  queue_name VARCHAR(64) NOT NULL,
  redelivered BOOLEAN NOT NULL,
  delivery_count INT NOT NULL,
  status VARCHAR(16) NOT NULL,
  error TEXT NULL,
  received_at DATETIME(3) NOT NULL,
  processed_at DATETIME(3) NULL,
  PRIMARY KEY (id),
  INDEX idx_delivery_log_event_id_status (event_id, status)
);

CREATE TABLE processed_events (
  consumer_name VARCHAR(32) NOT NULL,
  event_id CHAR(36) NOT NULL,
  processed_at DATETIME(3) NOT NULL,
  PRIMARY KEY (consumer_name, event_id)
);

CREATE TABLE sent_notifications (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id CHAR(36) NOT NULL,
  recipient VARCHAR(120) NOT NULL,
  subject VARCHAR(200) NOT NULL,
  sent_at DATETIME(3) NOT NULL,
  PRIMARY KEY (id)
);

USE analytics_db;

CREATE TABLE delivery_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id VARCHAR(64) NULL,
  service VARCHAR(32) NOT NULL,
  worker_id VARCHAR(64) NOT NULL,
  queue_name VARCHAR(64) NOT NULL,
  redelivered BOOLEAN NOT NULL,
  delivery_count INT NOT NULL,
  status VARCHAR(16) NOT NULL,
  error TEXT NULL,
  received_at DATETIME(3) NOT NULL,
  processed_at DATETIME(3) NULL,
  PRIMARY KEY (id),
  INDEX idx_delivery_log_event_id_status (event_id, status)
);

CREATE TABLE processed_events (
  consumer_name VARCHAR(32) NOT NULL,
  event_id CHAR(36) NOT NULL,
  processed_at DATETIME(3) NOT NULL,
  PRIMARY KEY (consumer_name, event_id)
);

CREATE TABLE course_stats (
  course_code VARCHAR(10) NOT NULL,
  semester CHAR(6) NOT NULL,
  enrollment_count INT NOT NULL,
  PRIMARY KEY (course_code, semester)
);

USE lms_db;

CREATE TABLE delivery_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id VARCHAR(64) NULL,
  service VARCHAR(32) NOT NULL,
  worker_id VARCHAR(64) NOT NULL,
  queue_name VARCHAR(64) NOT NULL,
  redelivered BOOLEAN NOT NULL,
  delivery_count INT NOT NULL,
  status VARCHAR(16) NOT NULL,
  error TEXT NULL,
  received_at DATETIME(3) NOT NULL,
  processed_at DATETIME(3) NULL,
  PRIMARY KEY (id),
  INDEX idx_delivery_log_event_id_status (event_id, status)
);

CREATE TABLE processed_events (
  consumer_name VARCHAR(32) NOT NULL,
  event_id CHAR(36) NOT NULL,
  processed_at DATETIME(3) NOT NULL,
  PRIMARY KEY (consumer_name, event_id)
);

CREATE TABLE class_members (
  student_id VARCHAR(10) NOT NULL,
  course_code VARCHAR(10) NOT NULL,
  semester CHAR(6) NOT NULL,
  joined_at DATETIME(3) NOT NULL,
  PRIMARY KEY (student_id, course_code, semester)
);
