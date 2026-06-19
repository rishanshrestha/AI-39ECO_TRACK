from __future__ import annotations

import os
import random
from datetime import date
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash


CATEGORIES = ("transport", "electricity", "food", "other")


def _load_db_config(project_root: Path) -> dict[str, str]:
    load_dotenv(project_root / ".env", override=False)
    return {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DB", "ecotrack_ai"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
    }


def _add_months(value: date, months: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + months
    year = month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


def _ensure_tables(cursor, connection) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS user_goals (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL UNIQUE,
            monthly_goal_kg DECIMAL(10,2) NOT NULL DEFAULT 270.00,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            CONSTRAINT fk_user_goals_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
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
            CONSTRAINT fk_monthly_emissions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    connection.commit()


def _get_demo_user(cursor, connection) -> int:
    cursor.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1")
    row = cursor.fetchone()
    if row:
        return int(row[0] if isinstance(row, (tuple, list)) else row.get("id"))

    password_hash = generate_password_hash("password123")
    cursor.execute(
        """
        INSERT INTO users (name, email, password, username, display_name, monthly_goal_kg)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            "Kabiraj Rana",
            "kabiraj.rana@ecotrack.local",
            password_hash,
            "kabiraj_rana",
            "Kabiraj Rana",
            270.0,
        ),
    )
    connection.commit()
    return int(cursor.lastrowid)


def _upsert_goal(cursor, connection, user_id: int, goal_kg: float) -> None:
    cursor.execute(
        """
        INSERT INTO user_goals (user_id, monthly_goal_kg)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE monthly_goal_kg = VALUES(monthly_goal_kg)
        """,
        (user_id, goal_kg),
    )
    cursor.execute("UPDATE users SET monthly_goal_kg = %s WHERE id = %s", (goal_kg, user_id))
    connection.commit()


def _generate_monthly_payload(start_month: date) -> list[tuple[int, int, str, float]]:
    rng = random.Random(39)
    seasonal = [1.06, 1.03, 0.99, 0.97, 0.95, 0.93, 0.96, 1.01, 1.04, 1.02, 0.98, 0.95]
    base_values = {
        "transport": 68.0,
        "electricity": 22.0,
        "food": 24.0,
        "other": 11.0,
    }

    payload: list[tuple[int, int, str, float]] = []
    for idx in range(12):
        month_value = _add_months(start_month, idx)
        drift = 1.0 + ((idx - 6) * 0.008)
        for category in CATEGORIES:
            baseline = base_values[category]
            volatility = rng.uniform(0.9, 1.1)
            category_bias = {
                "transport": rng.uniform(0.95, 1.08),
                "electricity": rng.uniform(0.92, 1.05),
                "food": rng.uniform(0.94, 1.08),
                "other": rng.uniform(0.9, 1.12),
            }[category]
            value = round(baseline * seasonal[idx] * drift * volatility * category_bias, 2)
            payload.append((month_value.year, month_value.month, category, value))
    return payload


def _seed_monthly_emissions(cursor, connection, user_id: int) -> None:
    start_month = _add_months(date.today().replace(day=1), -11)
    payload = _generate_monthly_payload(start_month)

    cursor.executemany(
        """
        INSERT INTO monthly_emissions (user_id, year, month, category, co2_kg)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE co2_kg = VALUES(co2_kg)
        """,
        [(user_id, year, month, category, value) for year, month, category, value in payload],
    )

    grouped: dict[tuple[int, int], dict[str, float]] = {}
    for year, month, category, value in payload:
        grouped.setdefault((year, month), {key: 0.0 for key in CATEGORIES})
        grouped[(year, month)][category] = value

    for (year, month), totals in grouped.items():
        total_kg = round(sum(totals.values()), 2)
        cursor.execute(
            """
            INSERT INTO monthly_summaries (
                user_id, year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                transport_kg = VALUES(transport_kg),
                food_kg = VALUES(food_kg),
                electricity_kg = VALUES(electricity_kg),
                total_kg = VALUES(total_kg),
                goal_kg = VALUES(goal_kg),
                updated_at = NOW()
            """,
            (
                user_id,
                year,
                month,
                totals["transport"],
                totals["food"],
                totals["electricity"],
                total_kg,
                270.0,
            ),
        )

    connection.commit()


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    config = _load_db_config(project_root)

    try:
        connection = mysql.connector.connect(**config)
    except mysql.connector.Error as exc:
        print(f"Unable to connect to MySQL: {exc}")
        return 1

    try:
        cursor = connection.cursor(dictionary=True)
        try:
            _ensure_tables(cursor, connection)
            user_id = _get_demo_user(cursor, connection)
            _upsert_goal(cursor, connection, user_id, 270.0)
            _seed_monthly_emissions(cursor, connection, user_id)
            print(f"Seeded monthly trend demo data for user_id={user_id}")
            return 0
        finally:
            cursor.close()
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
