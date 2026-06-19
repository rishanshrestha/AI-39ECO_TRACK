"""EcoTrack AI Flask application factory."""
import time
from datetime import datetime
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from flask import Flask, Response, redirect, request, url_for
from flask_login import current_user
from pymysql.err import ProgrammingError

from app.extensions import csrf, login_manager, mail, mysql, oauth
from app.models import auth_model
from app.models.user import User

pymysql.install_as_MySQLdb()


def timeago_filter(value):
    if value is None:
        return "Just now"
    if not isinstance(value, datetime):
        return str(value)

    delta = datetime.utcnow() - value
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        mins = seconds // 60
        return f"{mins} min ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hrs ago"
    if seconds < 172800:
        return "Yesterday"
    days = seconds // 86400
    return f"{days} days ago"


def create_app():
    """Create and configure the EcoTrack Flask app."""
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env", override=False)

    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object("app.config.Config")
    if not (app.config.get("ORS_API_KEY") or "").strip():
        print("WARNING: ORS_API_KEY missing from .env")
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.jinja_env.auto_reload = True
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["STATIC_VERSION"] = str(int(time.time()))
    app.jinja_env.filters["timeago"] = timeago_filter

    gemini_key = str(app.config.get("GEMINI_API_KEY") or "")
    if gemini_key:
        masked_key = f"{gemini_key[:4]}...{gemini_key[-4:]}" if len(gemini_key) > 8 else "***"
        app.logger.info("GEMINI_API_KEY loaded: %s (len=%d)", masked_key, len(gemini_key))
        print(f"GEMINI_API_KEY loaded: {masked_key} (len={len(gemini_key)})")
    else:
        app.logger.warning("GEMINI_API_KEY is missing or empty")
        print("GEMINI_API_KEY is missing or empty")

    mysql.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    oauth.init_app(app)
    mail.init_app(app)
    oauth.register(
        name="google",
        client_id=app.config.get("GOOGLE_CLIENT_ID"),
        client_secret=app.config.get("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access the dashboard."
    login_manager.login_message_category = "warning"

    def warn_if_critical_tables_missing() -> None:
        """Tell new developers to run the schema setup before they hit runtime errors."""
        critical_tables = [
            "users",
            "daily_emissions",
            "emission_logs",
            "transport_logs",
            "transport_modes",
            "transport_trips",
            "electricity_logs",
            "industry_fuel_consumption",
            "industry_emissions_intensity",
            "industry_risk",
            "food_items",
            "meal_logs",
            "meal_log_items",
            "monthly_summaries",
            "monthly_emissions",
            "user_goals",
            "daily_goals",
            "user_badges",
            "aqi_cache",
            "aqi_history",
            "chat_history",
            "commute_presets",
            "eco_tips_cache",
            "grid_sources",
            "forecast_cache",
            "prediction_cache",
            "anomaly_logs",
            "user_activity",
            "user_notifications",
            "user_preferences",
            "support_tickets",
            "password_reset_tokens",
            "emission_factors",
        ]

        cursor = mysql.connection.cursor()
        try:
            def _count_from_row(row) -> int:
                if not row:
                    return 0
                if isinstance(row, dict):
                    for key in ("COUNT(*)", "count(*)", "count", "table_count"):
                        if key in row and row[key] is not None:
                            return int(row[key])
                    return int(next(iter(row.values())) or 0)
                if isinstance(row, (tuple, list)):
                    return int(row[0] or 0)
                try:
                    return int(row)
                except (TypeError, ValueError):
                    return 0

            missing = []
            for table_name in critical_tables:
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_name = %s
                    """,
                    (app.config.get("MYSQL_DB", "ecotrack_ai"), table_name),
                )
                row = cursor.fetchone()
                table_count = _count_from_row(row)
                if not table_count:
                    missing.append(table_name)

            if missing:
                print("[EcoTrack] WARNING: Missing tables detected. Please run: python scripts/setup.py")
                app.logger.warning("Missing critical tables: %s", ", ".join(missing))
        finally:
            cursor.close()

    def ensure_user_profile_columns() -> None:
        """Add optional user profile columns if they don't exist yet."""
        cursor = mysql.connection.cursor()
        try:
            cursor.execute("SHOW COLUMNS FROM users LIKE 'username'")
            has_username = cursor.fetchone() is not None
            if not has_username:
                cursor.execute("ALTER TABLE users ADD COLUMN username VARCHAR(120) NULL")
            cursor.execute("SHOW COLUMNS FROM users LIKE 'display_name'")
            has_display_name = cursor.fetchone() is not None
            if not has_display_name:
                cursor.execute("ALTER TABLE users ADD COLUMN display_name VARCHAR(120) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'avatar_url'")
            has_avatar = cursor.fetchone() is not None
            if not has_avatar:
                cursor.execute("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(255) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'google_id'")
            has_google_id = cursor.fetchone() is not None
            if not has_google_id:
                cursor.execute("ALTER TABLE users ADD COLUMN google_id VARCHAR(128) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'oauth_provider'")
            has_oauth_provider = cursor.fetchone() is not None
            if not has_oauth_provider:
                cursor.execute("ALTER TABLE users ADD COLUMN oauth_provider VARCHAR(32) NULL")

            cursor.execute("SHOW INDEX FROM users WHERE Key_name = 'uq_users_google_id'")
            has_google_unique_idx = cursor.fetchone() is not None
            if not has_google_unique_idx:
                cursor.execute(
                    "CREATE UNIQUE INDEX uq_users_google_id ON users (google_id)"
                )

            if (
                (not has_username)
                or (not has_display_name)
                or (not has_avatar)
                or (not has_google_id)
                or (not has_oauth_provider)
                or (not has_google_unique_idx)
            ):
                mysql.connection.commit()
            cursor.execute("UPDATE users SET username = LOWER(REPLACE(SUBSTRING_INDEX(email, '@', 1), '.', '_')) WHERE username IS NULL OR username = ''")
            cursor.execute("UPDATE users SET display_name = COALESCE(display_name, name) WHERE display_name IS NULL OR display_name = ''")
            cursor.execute("SHOW INDEX FROM users WHERE Key_name = 'uq_users_username'")
            has_username_unique_idx = cursor.fetchone() is not None
            if not has_username_unique_idx:
                cursor.execute("CREATE UNIQUE INDEX uq_users_username ON users (username)")
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_chat_tables() -> None:
        """Create chat history storage if it doesn't exist yet."""
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    role VARCHAR(16) NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_chat_user (user_id),
                    INDEX idx_chat_created_at (created_at),
                    CONSTRAINT fk_chat_user FOREIGN KEY (user_id)
                        REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_account_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    default_view VARCHAR(24) NOT NULL DEFAULT 'personal',
                    co2_unit VARCHAR(24) NOT NULL DEFAULT 'kg',
                    date_format VARCHAR(24) NOT NULL DEFAULT 'DD/MM/YYYY',
                    is_public TINYINT(1) NOT NULL DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_user_preferences_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_notifications (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    weekly_summary TINYINT(1) NOT NULL DEFAULT 1,
                    alert_notifications TINYINT(1) NOT NULL DEFAULT 1,
                    goal_notifications TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_user_notifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    subject VARCHAR(120) NOT NULL,
                    message TEXT NOT NULL,
                    status VARCHAR(24) NOT NULL DEFAULT 'open',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_support_tickets_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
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
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_food_tables() -> None:
        def table_columns(table_name: str) -> set[str]:
            cursor.execute(f"SHOW COLUMNS FROM {table_name}")
            return {row["Field"] for row in (cursor.fetchall() or [])}

        def ensure_column(table_name: str, column_name: str, definition: str) -> None:
            if column_name not in table_columns(table_name):
                cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {definition}")

        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS food_items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    emission_factor DECIMAL(6,4) NOT NULL COMMENT 'kg CO2 per gram',
                    category ENUM('vegan','animal') NOT NULL,
                    icon VARCHAR(10),
                    meal_group VARCHAR(120),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uq_food_items_name (name)
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """
            )
            cursor.execute(
                """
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
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """
            )
            meal_log_columns = table_columns("meal_logs")
            if "id" not in meal_log_columns and "log_id" in meal_log_columns:
                cursor.execute("ALTER TABLE meal_logs CHANGE COLUMN log_id id INT AUTO_INCREMENT")
            ensure_column("meal_logs", "id", "id INT AUTO_INCREMENT PRIMARY KEY FIRST")
            ensure_column("meal_logs", "user_id", "user_id INT NOT NULL")
            ensure_column(
                "meal_logs",
                "meal_type",
                "meal_type ENUM('Breakfast','Lunch','Dinner','Snack') NOT NULL DEFAULT 'Snack'",
            )
            ensure_column("meal_logs", "log_date", "log_date DATE NOT NULL DEFAULT (CURRENT_DATE)")
            ensure_column("meal_logs", "total_co2", "total_co2 DECIMAL(8,4) NOT NULL DEFAULT 0")
            ensure_column("meal_logs", "is_vegan", "is_vegan TINYINT(1) DEFAULT 0")
            ensure_column("meal_logs", "created_at", "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            ensure_column("food_items", "meal_group", "meal_group VARCHAR(120)")
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS meal_log_items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    meal_log_id INT NOT NULL,
                    food_item_id INT NOT NULL,
                    grams DECIMAL(8,2) NOT NULL,
                    co2_contribution DECIMAL(8,4) NOT NULL,
                    FOREIGN KEY (meal_log_id) REFERENCES meal_logs(id) ON DELETE CASCADE,
                    FOREIGN KEY (food_item_id) REFERENCES food_items(id)
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """
            )
            ensure_column("meal_log_items", "food_name", "food_name VARCHAR(100)")
            ensure_column(
                "meal_log_items",
                "category",
                "category ENUM('plants','dairy','meat','fish') NOT NULL DEFAULT 'plants'",
            )
            ensure_column(
                "meal_log_items",
                "meal_type",
                "meal_type ENUM('Breakfast','Lunch','Dinner','Snack') NOT NULL DEFAULT 'Snack'",
            )
            ensure_column(
                "meal_log_items",
                "co2_value",
                "co2_value DECIMAL(8,4) NOT NULL DEFAULT 0",
            )
            ensure_column(
                "meal_log_items",
                "logged_at",
                "logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            )
            cursor.execute(
                """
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
                )
                """
            )
            ensure_column(
                "emission_logs",
                "log_date",
                "log_date DATE NOT NULL DEFAULT (CURRENT_DATE)",
            )
            cursor.execute("DELETE FROM meal_log_items")
            cursor.execute("DELETE FROM food_items")
            cursor.executemany(
                """
                INSERT INTO food_items (name, emission_factor, category, icon, meal_group)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [
                    ("Chiura (Beaten Rice)", "0.0028", "vegan", "🥣", "Breakfast"),
                    ("Roti", "0.0011", "vegan", "🍞", "Breakfast"),
                    ("Tea (Chiya)", "0.0004", "vegan", "🍵", "Breakfast"),
                    ("Aalu Tarkari", "0.0005", "vegan", "🥔", "Breakfast"),
                    ("Eggs", "0.0043", "animal", "🥚", "Breakfast"),
                    ("Milk", "0.0021", "animal", "🥛", "Breakfast"),
                    ("Yogurt (Dahi)", "0.0021", "animal", "🍶", "Breakfast"),
                    ("Dal Bhat", "0.0022", "vegan", "🍚", "Lunch"),
                    ("Saag", "0.0004", "vegan", "🥬", "Lunch"),
                    ("Achar", "0.0006", "vegan", "🌶️", "Lunch"),
                    ("Aalu Tama", "0.0006", "vegan", "🥔", "Lunch"),
                    ("Chicken Curry", "0.0069", "animal", "🍗", "Lunch"),
                    ("Buff Curry", "0.0274", "animal", "🍖", "Lunch"),
                    ("Ghee", "0.0138", "animal", "🧈", "Lunch"),
                    ("Veg Thukpa", "0.0011", "vegan", "🍜", "Dinner"),
                    ("Veg Momo", "0.0020", "vegan", "🥟", "Dinner"),
                    ("Dhido", "0.0012", "vegan", "🌾", "Dinner"),
                    ("Vegetable Soup", "0.0005", "vegan", "🥣", "Dinner"),
                    ("Chicken Momo", "0.0069", "animal", "🍗", "Dinner"),
                    ("Buff Momo", "0.0274", "animal", "🍖", "Dinner"),
                    ("Paneer Curry", "0.0138", "animal", "🧀", "Dinner"),
                    ("Bhuteko Makai", "0.0011", "vegan", "🌽", "Snack"),
                    ("Peanuts", "0.0016", "vegan", "🥜", "Snack"),
                    ("Chatpate", "0.0014", "vegan", "🥔", "Snack"),
                    ("Banana", "0.0004", "vegan", "🍌", "Snack"),
                    ("Boiled Egg", "0.0043", "animal", "🥚", "Snack"),
                    ("Cheese Stick", "0.0138", "animal", "🧀", "Snack"),
                    ("Ice Cream", "0.0138", "animal", "🍦", "Snack"),
                ],
            )
            try:
                cursor.execute("SHOW COLUMNS FROM emission_logs LIKE 'food_co2'")
                if cursor.fetchone() is None:
                    cursor.execute("ALTER TABLE emission_logs ADD COLUMN food_co2 DECIMAL(8,4) DEFAULT 0")
            except ProgrammingError as exc:
                if not exc.args or exc.args[0] != 1146:
                    raise
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_monthly_trends_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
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
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_eco_tips_cache_table() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS eco_tips_cache (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    top_source VARCHAR(50) NOT NULL,
                    context_signature VARCHAR(64) NULL,
                    tips_json TEXT NOT NULL,
                    generated_at DATETIME NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute("SHOW COLUMNS FROM eco_tips_cache")
            columns = {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}
            if "context_signature" not in columns:
                cursor.execute("ALTER TABLE eco_tips_cache ADD COLUMN context_signature VARCHAR(64) NULL AFTER top_source")
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_prediction_cache_table() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS prediction_cache (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    target_date DATE NOT NULL,
                    predicted_total_kg FLOAT NOT NULL,
                    predicted_transport_kg FLOAT DEFAULT 0,
                    predicted_electricity_kg FLOAT DEFAULT 0,
                    predicted_food_kg FLOAT DEFAULT 0,
                    predicted_other_kg FLOAT DEFAULT 0,
                    generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uq_prediction_user_date (user_id, target_date),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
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
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_goals (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    monthly_goal_kg DECIMAL(10,2) NOT NULL DEFAULT 270.00,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_electricity_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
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
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS grid_sources (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(100) NOT NULL UNIQUE,
                    co2_factor DECIMAL(8,4) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.executemany(
                "INSERT IGNORE INTO grid_sources (name, co2_factor) VALUES (%s, %s)",
                [
                    ("Nepal Grid", 0.04),
                    ("Hydropower", 0.01),
                    ("Solar", 0.0),
                    ("Diesel Generator", 0.78),
                ],
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_simulator_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS emission_factors (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    factor_key VARCHAR(64) NOT NULL,
                    factor_group VARCHAR(32) NOT NULL,
                    label VARCHAR(120) NOT NULL,
                    step_index TINYINT NULL,
                    factor_value DECIMAL(12,4) NOT NULL,
                    unit VARCHAR(32) NOT NULL DEFAULT 'kg CO2/day',
                    notes TEXT NULL,
                    is_active TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    UNIQUE KEY uq_emission_factors_key (factor_key),
                    INDEX idx_emission_factors_group (factor_group),
                    INDEX idx_emission_factors_active (is_active)
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """
            )
            cursor.executemany(
                """
                INSERT IGNORE INTO emission_factors (
                    factor_key, factor_group, label, step_index, factor_value, unit, notes
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    ("transport_car_use_reduction_pct_per_slider_pct", "transport", "Car use reduction efficiency", None, 0.7500, "percent", "Each slider point trims about 0.75% of transport emissions."),
                    ("transport_transit_day_reduction_pct", "transport", "Transit day reduction", None, 5.0000, "percent", "Each transit day trims about 5% of transport emissions."),
                    ("electricity_green_mix_reduction_pct_per_slider_pct", "electricity", "Green electricity reduction efficiency", None, 0.8000, "percent", "Each slider point trims about 0.8% of electricity emissions."),
                    ("trees_absorbed_per_year", "environment", "Trees absorbed per year", None, 21.0000, "kg CO2/year", "Standard tree absorption constant."),
                    ("fuel_cost_per_km", "economics", "Fuel cost per km", None, 0.1200, "currency/km", "Cost used for transport savings estimation."),
                    ("car_co2_per_km", "transport", "Car CO2 per km", None, 0.1920, "kg CO2/km", "Average car emissions used to translate savings into cost."),
                    ("diet_meat_heavy", "diet", "Meat-heavy", 0, 0.0000, "percent", "Diet slider step 0"),
                    ("diet_omnivore", "diet", "Omnivore", 1, 20.0000, "percent", "Diet slider step 1"),
                    ("diet_vegetarian", "diet", "Vegetarian", 2, 45.0000, "percent", "Diet slider step 2"),
                    ("diet_vegan", "diet", "Vegan", 3, 70.0000, "percent", "Diet slider step 3"),
                ],
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_goal_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_goals (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    target_kg DECIMAL(4,1) NOT NULL DEFAULT 10.0,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_daily_goals_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_badges (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    badge_code VARCHAR(50) NOT NULL,
                    earned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uniq_user_badge (user_id, badge_code),
                    CONSTRAINT fk_user_badges_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    with app.app_context():
        from app.models.transport_model import ensure_transport_schema
        from app.models.industry_emission import ensure_industry_schema

        ensure_transport_schema()
        ensure_industry_schema()
        warn_if_critical_tables_missing()
        ensure_user_profile_columns()
        ensure_chat_tables()
        ensure_account_tables()
        ensure_food_tables()
        ensure_monthly_trends_tables()
        ensure_eco_tips_cache_table()
        ensure_prediction_cache_table()
        ensure_electricity_tables()
        ensure_simulator_tables()
        ensure_goal_tables()

    @login_manager.user_loader
    def load_user(user_id: str):
        row = auth_model.fetch_user_by_id(user_id)
        return User.from_row(row) if row else None

    from app.routes.ai_routes import ai_bp
    from app.routes.alerts import alerts_bp
    from app.routes.account import account_bp
    from app.routes.chatbot import chat_api_bp, chatbot_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.environment import environment_bp
    from app.routes.food import food_bp
    from app.routes.footprint import footprint_bp
    from app.routes.industry import industry_bp
    from app.routes.legal import legal_bp
    from app.routes.monthly_trends import monthly_trends_bp
    from app.routes.anomaly import anomaly_bp
    from app.routes.reports_routes import reports_bp
    from app.routes.simulation import simulation_bp
    from app.routes.forecast import forecast_bp
    from app.routes.auth import auth_bp
    from app.routes.weather import weather_bp
    from app.routes.goals import goals_bp
    from app.controllers.electricity_controller import electricity_bp
    from app.controllers.carbon_overview_controller import carbon_overview_bp
    from app.controllers.transport_controller import transport_api_bp, transport_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(footprint_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(industry_bp)
    app.register_blueprint(legal_bp)
    app.register_blueprint(monthly_trends_bp)
    app.register_blueprint(anomaly_bp)
    app.register_blueprint(environment_bp)
    app.register_blueprint(food_bp)
    app.register_blueprint(simulation_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(chat_api_bp)
    app.register_blueprint(forecast_bp)
    app.register_blueprint(weather_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(electricity_bp)
    app.register_blueprint(carbon_overview_bp)
    app.register_blueprint(transport_bp)
    app.register_blueprint(transport_api_bp)
    csrf.exempt(transport_bp)
    csrf.exempt(transport_api_bp)

    @app.before_request
    def prevent_auth_pages_for_logged_in_users():
        if not current_user.is_authenticated:
            return None
        blocked_endpoints = {
            "auth.login",
            "auth.register",
            "auth.signup",
            "auth.forgot_password",
            "auth.reset_password",
            "dashboard.landing",
        }
        if request.endpoint in blocked_endpoints:
            return redirect(url_for("dashboard.dashboard"))
        return None

    @app.context_processor
    def inject_static_version():
        unread_count = 0
        if current_user.is_authenticated:
            try:
                from app.controllers import alerts_controller

                unread_count = alerts_controller.unread_alerts_count(int(current_user.id))
            except Exception:
                unread_count = 0
        return {
            "static_version": app.config.get("STATIC_VERSION", "dev"),
            "current_user": current_user,
            "unread_count": unread_count,
            "active_alerts": unread_count,
        }

    @app.after_request
    def disable_response_cache(response: Response):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    return app

