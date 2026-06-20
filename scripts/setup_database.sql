CREATE TABLE IF NOT EXISTS food_items (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  emission_factor DECIMAL(6,4) NOT NULL COMMENT 'kg CO2 per gram',
  category ENUM('vegan','animal') NOT NULL,
  icon VARCHAR(10),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_food_items_name (name)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meal_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  meal_type ENUM('Breakfast','Lunch','Dinner','Snack') NOT NULL,
  log_date DATE NOT NULL,
  total_co2 DECIMAL(8,4) NOT NULL DEFAULT 0,
  is_vegan TINYINT(1) DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_meal_logs_user_date (user_id, log_date),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meal_log_items (
  id INT AUTO_INCREMENT PRIMARY KEY,
  meal_log_id INT NOT NULL,
  food_item_id INT NOT NULL,
  grams DECIMAL(8,2) NOT NULL,
  co2_contribution DECIMAL(8,4) NOT NULL,
  FOREIGN KEY (meal_log_id) REFERENCES meal_logs(id) ON DELETE CASCADE,
  FOREIGN KEY (food_item_id) REFERENCES food_items(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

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
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS grid_sources (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL UNIQUE,
  co2_factor DECIMAL(8,4) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT IGNORE INTO food_items (name, emission_factor, category, icon) VALUES
('Chicken breast', 0.0069, 'animal', '🍗'),
('Beef (minced)',  0.0274, 'animal', '🥩'),
('Eggs',          0.0043, 'animal', '🥚'),
('Milk',          0.0021, 'animal', '🥛'),
('Cheese',        0.0138, 'animal', '🧀'),
('Salmon',        0.0058, 'animal', '🐟'),
('Rice',          0.0028, 'vegan',  '🍚'),
('Lentils',       0.0009, 'vegan',  '🫘'),
('Tofu',          0.0020, 'vegan',  '🟨'),
('Bread',         0.0011, 'vegan',  '🍞'),
('Potato',        0.0005, 'vegan',  '🥔'),
('Broccoli',      0.0004, 'vegan',  '🥦');

SET @has_food_co2 = (
  SELECT COUNT(*)
  FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'emission_logs'
    AND COLUMN_NAME = 'food_co2'
);
SET @food_co2_sql = IF(
  @has_food_co2 = 0,
  'ALTER TABLE emission_logs ADD COLUMN food_co2 DECIMAL(8,4) DEFAULT 0',
  'SELECT ''food_co2 already exists'' AS status'
);
PREPARE food_co2_stmt FROM @food_co2_sql;
EXECUTE food_co2_stmt;
DEALLOCATE PREPARE food_co2_stmt;

INSERT IGNORE INTO grid_sources (name, co2_factor) VALUES
('Nepal Grid', 0.0400),
('Hydropower', 0.0100),
('Solar', 0.0000),
('Diesel Generator', 0.7800);
