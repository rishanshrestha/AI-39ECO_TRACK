from app.utils.db import get_db

db = get_db()

cursor = db.cursor()

# USERS TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS users(
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100),
    email VARCHAR(120),
    password VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# TRANSPORT TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS transport_entries(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    transport_type VARCHAR(50),
    distance FLOAT,
    emission FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# ELECTRICITY TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS electricity_entries(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    units FLOAT,
    emission FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# FOOD TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS food_entries(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    food_type VARCHAR(50),
    quantity FLOAT,
    emission FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# Activity TABLE
cursor.execute("""
CREATE TABLE IF NOT EXISTS activities(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    activity_type VARCHAR(50),
    emission FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# Monthly Trend TABLE
cursor.execute("""
CREATE TABLE IF NOT EXISTS monthly_trends(
    id INT AUTO_INCREMENT PRIMARY KEY,

    user_id INT,
    month VARCHAR(20),
    transport_emission FLOAT DEFAULT 0,
    electricity_emission FLOAT DEFAULT 0,
    food_emission FLOAT DEFAULT 0,
    total_emission FLOAT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
)
""")

db.commit()

print("Tables Created Successfully")