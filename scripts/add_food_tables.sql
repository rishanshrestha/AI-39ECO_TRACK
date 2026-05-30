CREATE TABLE IF NOT EXISTS food_items (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  emission_factor DECIMAL(6,4) NOT NULL COMMENT 'kg CO2 per gram',
  category ENUM('vegan','animal') NOT NULL,
  icon VARCHAR(10),
  meal_group VARCHAR(120),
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

DELETE FROM meal_log_items;
DELETE FROM food_items;

INSERT INTO food_items (name, emission_factor, category, icon, meal_group) VALUES
('Chiura (Beaten Rice)', 0.0028, 'vegan', '🥣', 'Breakfast'),
('Roti', 0.0011, 'vegan', '🍞', 'Breakfast'),
('Tea (Chiya)', 0.0004, 'vegan', '🍵', 'Breakfast'),
('Aalu Tarkari', 0.0005, 'vegan', '🥔', 'Breakfast'),
('Eggs', 0.0043, 'animal', '🥚', 'Breakfast'),
('Milk', 0.0021, 'animal', '🥛', 'Breakfast'),
('Yogurt (Dahi)', 0.0021, 'animal', '🍶', 'Breakfast'),
('Dal Bhat', 0.0022, 'vegan', '🍚', 'Lunch'),
('Saag', 0.0004, 'vegan', '🥬', 'Lunch'),
('Achar', 0.0006, 'vegan', '🌶️', 'Lunch'),
('Aalu Tama', 0.0006, 'vegan', '🥔', 'Lunch'),
('Chicken Curry', 0.0069, 'animal', '🍗', 'Lunch'),
('Buff Curry', 0.0274, 'animal', '🍖', 'Lunch'),
('Ghee', 0.0138, 'animal', '🧈', 'Lunch'),
('Veg Thukpa', 0.0011, 'vegan', '🍜', 'Dinner'),
('Veg Momo', 0.0020, 'vegan', '🥟', 'Dinner'),
('Dhido', 0.0012, 'vegan', '🌾', 'Dinner'),
('Vegetable Soup', 0.0005, 'vegan', '🥣', 'Dinner'),
('Chicken Momo', 0.0069, 'animal', '🍗', 'Dinner'),
('Buff Momo', 0.0274, 'animal', '🍖', 'Dinner'),
('Paneer Curry', 0.0138, 'animal', '🧀', 'Dinner'),
('Bhuteko Makai', 0.0011, 'vegan', '🌽', 'Snack'),
('Peanuts', 0.0016, 'vegan', '🥜', 'Snack'),
('Chatpate', 0.0014, 'vegan', '🥔', 'Snack'),
('Banana', 0.0004, 'vegan', '🍌', 'Snack'),
('Boiled Egg', 0.0043, 'animal', '🥚', 'Snack'),
('Cheese Stick', 0.0138, 'animal', '🧀', 'Snack'),
('Ice Cream', 0.0138, 'animal', '🍦', 'Snack');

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
