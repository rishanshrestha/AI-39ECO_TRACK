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

CREATE TABLE IF NOT EXISTS user_goals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    monthly_goal_kg DECIMAL(10,2) NOT NULL DEFAULT 270.00,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS monthly_emissions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    year SMALLINT NOT NULL,
    month TINYINT NOT NULL,
    category ENUM('transport', 'electricity', 'food', 'other') NOT NULL,
    co2_kg DECIMAL(10,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_monthly_emissions_user_period_category (user_id, year, month, category),
    INDEX idx_monthly_emissions_user_period (user_id, year, month),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
