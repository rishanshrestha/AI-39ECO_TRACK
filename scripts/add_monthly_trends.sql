CREATE TABLE IF NOT EXISTS emission_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    log_date DATE NOT NULL,
    transport_kg FLOAT DEFAULT 0,
    food_kg FLOAT DEFAULT 0,
    electricity_kg FLOAT DEFAULT 0,
    total_kg FLOAT GENERATED ALWAYS AS (transport_kg + food_kg + electricity_kg) STORED,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_date (user_id, log_date),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS monthly_summaries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    year SMALLINT NOT NULL,
    month TINYINT NOT NULL,
    transport_kg FLOAT DEFAULT 0,
    food_kg FLOAT DEFAULT 0,
    electricity_kg FLOAT DEFAULT 0,
    total_kg FLOAT DEFAULT 0,
    goal_kg FLOAT DEFAULT 270,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_month (user_id, year, month),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
