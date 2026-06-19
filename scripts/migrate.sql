-- Run this once after cloning the project

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(190) NOT NULL,
    password VARCHAR(255) NOT NULL,
    username VARCHAR(120) NULL,
    display_name VARCHAR(120) NULL,
    avatar_url VARCHAR(255) NULL,
    google_id VARCHAR(128) NULL,
    oauth_provider VARCHAR(32) NULL,
    plan VARCHAR(32) NULL,
    monthly_goal_kg DECIMAL(10,2) NOT NULL DEFAULT 270.00,
    electricity_monthly_target_kg DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_users_email (email),
    UNIQUE KEY uq_users_username (username),
    UNIQUE KEY uq_users_google_id (google_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_goals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    monthly_goal_kg DECIMAL(10,2) NOT NULL DEFAULT 270.00,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_goals_user (user_id),
    CONSTRAINT fk_user_goals_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS transport_modes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    icon_class VARCHAR(64) NULL,
    fuel_type VARCHAR(32) NULL,
    co2_per_km DECIMAL(8,4) NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_transport_modes_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS food_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    emission_factor DECIMAL(6,4) NOT NULL COMMENT 'kg CO2 per gram',
    category ENUM('vegan', 'animal') NOT NULL,
    icon VARCHAR(10),
    meal_group VARCHAR(120),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_food_items_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS grid_sources (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    co2_factor DECIMAL(8,4) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_grid_sources_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS aqi_cache (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(100) NOT NULL DEFAULT 'kathmandu',
    data JSON NOT NULL,
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_aqi_cache_city (city),
    INDEX idx_aqi_cache_city_fetched (city, fetched_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS aqi_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(100) NOT NULL,
    aqi INT NULL,
    pm25 DECIMAL(10,2) NULL,
    pm10 DECIMAL(10,2) NULL,
    o3 DECIMAL(10,2) NULL,
    no2 DECIMAL(10,2) NULL,
    temperature_c DECIMAL(10,2) NULL,
    humidity_pct INT NULL,
    source VARCHAR(100) NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_aqi_history_city_recorded (city, recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS forecast_cache (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    target_date DATE NOT NULL,
    predicted_kg FLOAT NOT NULL,
    lower_bound FLOAT NULL,
    upper_bound FLOAT NULL,
    generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_forecast_user_date (user_id, target_date),
    INDEX idx_forecast_cache_user_date (user_id, target_date),
    CONSTRAINT fk_forecast_cache_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_chat_history_user (user_id),
    INDEX idx_chat_history_created_at (created_at),
    CONSTRAINT fk_chat_history_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_preferences (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    default_view VARCHAR(24) NOT NULL DEFAULT 'personal',
    co2_unit VARCHAR(24) NOT NULL DEFAULT 'kg',
    date_format VARCHAR(24) NOT NULL DEFAULT 'DD/MM/YYYY',
    is_public TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_preferences_user (user_id),
    CONSTRAINT fk_user_preferences_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    weekly_summary TINYINT(1) NOT NULL DEFAULT 1,
    alert_notifications TINYINT(1) NOT NULL DEFAULT 1,
    goal_notifications TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_notifications_user (user_id),
    CONSTRAINT fk_user_notifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS support_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    subject VARCHAR(120) NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'open',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_support_tickets_user_created (user_id, created_at),
    CONSTRAINT fk_support_tickets_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_activity (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category VARCHAR(64) NOT NULL,
    co2_kg DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    activity_date DATE NULL,
    notes TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_activity_user_created (user_id, created_at),
    CONSTRAINT fk_user_activity_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS daily_emissions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    log_date DATE NOT NULL,
    transport_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    food_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    electricity_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    total_kg DECIMAL(10,4) GENERATED ALWAYS AS (transport_kg + food_kg + electricity_kg) STORED,
    goal_kg DECIMAL(10,4) NOT NULL DEFAULT 270,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_daily_emissions_user_date (user_id, log_date),
    INDEX idx_daily_emissions_user_date (user_id, log_date),
    CONSTRAINT fk_daily_emissions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS transport_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    mode VARCHAR(30) NOT NULL,
    mode_id INT NULL,
    transport_mode VARCHAR(30) NULL,
    origin VARCHAR(255) NOT NULL,
    origin_name VARCHAR(255) NULL,
    destination VARCHAR(255) NOT NULL,
    destination_name VARCHAR(255) NULL,
    from_location VARCHAR(255) NULL,
    to_location VARCHAR(255) NULL,
    notes VARCHAR(255) NULL,
    route_label VARCHAR(255) NULL,
    distance_km DECIMAL(10,2) NOT NULL,
    co2_kg DECIMAL(10,4) NOT NULL,
    trip_date DATE NOT NULL,
    date DATE NULL,
    logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_transport_logs_user_created (user_id, created_at),
    INDEX idx_transport_logs_trip_date (trip_date),
    INDEX idx_transport_logs_logged_at (logged_at),
    CONSTRAINT fk_transport_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_transport_logs_mode FOREIGN KEY (mode_id) REFERENCES transport_modes(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS transport_trips (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    transport_mode_id INT NULL,
    mode VARCHAR(30) NULL,
    origin VARCHAR(255) NOT NULL,
    destination VARCHAR(255) NOT NULL,
    distance_km DECIMAL(10,2) NOT NULL,
    co2_kg DECIMAL(10,4) NOT NULL,
    trip_date DATE NOT NULL,
    notes TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_transport_trips_user_trip_date (user_id, trip_date),
    CONSTRAINT fk_transport_trips_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_transport_trips_mode FOREIGN KEY (transport_mode_id) REFERENCES transport_modes(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS commute_presets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    transport_mode_id INT NULL,
    preset_name VARCHAR(120) NOT NULL,
    origin VARCHAR(255) NOT NULL,
    destination VARCHAR(255) NOT NULL,
    is_default TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_commute_presets_user_name (user_id, preset_name),
    INDEX idx_commute_presets_user_default (user_id, is_default),
    CONSTRAINT fk_commute_presets_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_commute_presets_mode FOREIGN KEY (transport_mode_id) REFERENCES transport_modes(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS electricity_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    appliance_name VARCHAR(100) NOT NULL,
    power_watts INT NOT NULL,
    duration_hours DECIMAL(8,2) NOT NULL,
    num_units INT NOT NULL DEFAULT 1,
    grid_source VARCHAR(100) NOT NULL,
    grid_factor DECIMAL(8,4) NOT NULL,
    energy_kwh DECIMAL(10,4) NOT NULL,
    co2_kg DECIMAL(10,4) NOT NULL,
    logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_electricity_logs_user_logged (user_id, logged_at),
    CONSTRAINT fk_electricity_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meal_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    meal_type ENUM('Breakfast', 'Lunch', 'Dinner', 'Snack') NOT NULL,
    log_date DATE NOT NULL,
    total_co2 DECIMAL(8,4) NOT NULL DEFAULT 0,
    is_vegan TINYINT(1) DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_meal_logs_user_date (user_id, log_date),
    CONSTRAINT fk_meal_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meal_log_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    meal_log_id INT NOT NULL,
    food_item_id INT NOT NULL,
    food_name VARCHAR(100) NULL,
    category ENUM('plants', 'dairy', 'meat', 'fish') NOT NULL DEFAULT 'plants',
    meal_type ENUM('Breakfast', 'Lunch', 'Dinner', 'Snack') NOT NULL DEFAULT 'Snack',
    grams DECIMAL(8,2) NOT NULL,
    co2_contribution DECIMAL(8,4) NOT NULL,
    co2_value DECIMAL(8,4) NOT NULL DEFAULT 0,
    logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_meal_log_items_meal_log (meal_log_id),
    INDEX idx_meal_log_items_food_item (food_item_id),
    CONSTRAINT fk_meal_log_items_meal_log FOREIGN KEY (meal_log_id) REFERENCES meal_logs(id) ON DELETE CASCADE,
    CONSTRAINT fk_meal_log_items_food_item FOREIGN KEY (food_item_id) REFERENCES food_items(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS emission_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    log_date DATE NOT NULL,
    transport_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    food_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    electricity_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    food_co2 DECIMAL(10,4) NOT NULL DEFAULT 0,
    total_co2 DECIMAL(10,4) NOT NULL DEFAULT 0,
    total_kg DECIMAL(10,4) GENERATED ALWAYS AS (transport_kg + food_kg + electricity_kg) STORED,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_emission_logs_user_date (user_id, log_date),
    INDEX idx_emission_logs_user_date (user_id, log_date),
    CONSTRAINT fk_emission_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS monthly_summaries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    year SMALLINT NOT NULL,
    month TINYINT NOT NULL,
    transport_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    food_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    electricity_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    total_kg DECIMAL(10,4) NOT NULL DEFAULT 0,
    goal_kg DECIMAL(10,4) NOT NULL DEFAULT 270,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_monthly_summaries_user_month (user_id, year, month),
    CONSTRAINT fk_monthly_summaries_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
    CONSTRAINT fk_monthly_emissions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS eco_tips_cache (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    top_source VARCHAR(50) NOT NULL,
    context_signature VARCHAR(64) NULL,
    tips_json TEXT NOT NULL,
    generated_at DATETIME NOT NULL,
    INDEX idx_eco_tips_cache_user_generated (user_id, generated_at),
    INDEX idx_eco_tips_cache_user_signature (user_id, context_signature),
    CONSTRAINT fk_eco_tips_cache_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash CHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_prt_user_id (user_id),
    INDEX idx_prt_token_hash (token_hash),
    INDEX idx_prt_expires_at (expires_at),
    CONSTRAINT fk_prt_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    severity ENUM('high', 'medium', 'low', 'info') NOT NULL,
    category ENUM('transport', 'electricity', 'food', 'aqi', 'compliance', 'system', 'emission') NOT NULL,
    source VARCHAR(100),
    is_read BOOLEAN DEFAULT FALSE,
    is_resolved BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_alerts_user_created (user_id, created_at),
    CONSTRAINT fk_alerts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS compliance_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    report_name VARCHAR(255) NOT NULL DEFAULT 'Compliance Report',
    due_date DATE NOT NULL,
    is_verified TINYINT(1) NULL,
    verified TINYINT(1) NULL,
    is_data_verified TINYINT(1) NULL,
    verification_status VARCHAR(32) NULL,
    description TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_compliance_reports_user_due (user_id, due_date),
    INDEX idx_compliance_reports_due_date (due_date),
    CONSTRAINT fk_compliance_reports_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS activity_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category VARCHAR(64) NOT NULL,
    activity_name VARCHAR(255) NOT NULL,
    amount DECIMAL(10,2) NOT NULL DEFAULT 0,
    unit VARCHAR(24) NOT NULL DEFAULT 'kg',
    co2_kg DECIMAL(10,2) NOT NULL DEFAULT 0,
    logged_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_activity_logs_user_logged (user_id, logged_at),
    CONSTRAINT fk_activity_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS daily_goals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    daily_limit_kg DECIMAL(10,2) NOT NULL DEFAULT 10.00,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_daily_goals_user (user_id),
    CONSTRAINT fk_daily_goals_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ai_insights (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    message TEXT NOT NULL,
    insight_type VARCHAR(64) NOT NULL DEFAULT 'general',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_ai_insights_user_created (user_id, created_at),
    CONSTRAINT fk_ai_insights_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
