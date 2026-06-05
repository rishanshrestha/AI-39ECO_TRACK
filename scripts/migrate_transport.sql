CREATE TABLE IF NOT EXISTS transport_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    mode VARCHAR(32) NOT NULL,
    distance_km FLOAT NOT NULL,
    co2_kg FLOAT NOT NULL,
    note VARCHAR(200) DEFAULT NULL,
    logged_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_logged_at (logged_at)
);
