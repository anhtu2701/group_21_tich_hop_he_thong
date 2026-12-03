USE academic_db;

CREATE TABLE IF NOT EXISTS outbox (
  id BIGINT NOT NULL AUTO_INCREMENT,
  event_id CHAR(36) NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME(3) NOT NULL,
  sent_at DATETIME(3) NULL,
  last_error TEXT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_outbox_event_id (event_id),
  INDEX idx_outbox_sent_at_id (sent_at, id),
  CONSTRAINT fk_outbox_event FOREIGN KEY (event_id) REFERENCES published_events (event_id)
);
