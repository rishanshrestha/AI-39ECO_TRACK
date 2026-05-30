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

DELETE FROM food_items;

INSERT INTO food_items (name, emission_factor, category, icon, meal_group) VALUES
('Eggs', 0.0043, 'animal', '🥚', 'Breakfast'),
('Milk', 0.0021, 'animal', '🥛', 'Breakfast'),
('Chiura (Beaten Rice)', 0.0028, 'vegan', '🍘', 'Breakfast,Snack'),
('Bread', 0.0011, 'animal', '🍞', 'Breakfast,Snack'),
('Yogurt (Dahi)', 0.0021, 'animal', '🥣', 'Breakfast,Snack'),
('Tea (Chiya)', 0.0004, 'animal', '🍵', 'Breakfast'),
('Roti', 0.0011, 'animal', '🫓', 'Breakfast,Dinner'),
('Rice (Bhat)', 0.0028, 'vegan', '🍚', 'Lunch,Dinner'),
('Dal', 0.0009, 'vegan', '🥣', 'Lunch,Dinner'),
('Potato Curry (Aloo Tarkari)', 0.0005, 'vegan', '🥔', 'Lunch'),
('Seasonal Vegetables (Tarkari)', 0.0004, 'vegan', '🥬', 'Lunch,Dinner'),
('Chicken', 0.0069, 'animal', '🐔', 'Lunch,Dinner'),
('Buff (Buffalo Meat)', 0.0274, 'animal', '🐃', 'Lunch'),
('Gundruk', 0.0004, 'vegan', '🥬', 'Lunch'),
('Mutton', 0.0274, 'animal', '🍖', 'Dinner'),
('Soybeans (Bhatmas)', 0.0020, 'vegan', '🫘', 'Dinner'),
('Momo', 0.0069, 'animal', '🥟', 'Snack'),
('Roasted Soybeans (Bhatmas)', 0.0020, 'vegan', '🫘', 'Snack'),
('Milk Tea (Chiya)', 0.0021, 'animal', '🥛', 'Snack'),
('Sel Roti', 0.0011, 'animal', '🍩', 'Snack');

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
