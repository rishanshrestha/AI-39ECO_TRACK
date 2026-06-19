ALTER TABLE emission_logs ADD INDEX idx_user_logged (user_id, logged_at);
