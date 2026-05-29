"""Data-access helpers for meal logging."""
from __future__ import annotations

from typing import Iterable

from app.extensions import mysql


def create_cursor():
    return mysql.connection.cursor()


def commit() -> None:
    mysql.connection.commit()


def rollback() -> None:
    mysql.connection.rollback()


def fetch_foods():
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            SELECT id, name, emoji, emission_factor, is_animal
            FROM foods
            """
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()


def fetch_food_factors(food_ids: Iterable[str]) -> dict[str, float]:
    ids = [food_id for food_id in food_ids if food_id]
    if not ids:
        return {}
    placeholders = ", ".join(["%s"] * len(ids))
    cursor = create_cursor()
    try:
        cursor.execute(
            f"SELECT id, emission_factor FROM foods WHERE id IN ({placeholders})",
            tuple(ids),
        )
        rows = cursor.fetchall() or []
        return {row["id"]: float(row["emission_factor"]) for row in rows}
    finally:
        cursor.close()


def fetch_emission_log(user_id: int | str, log_date) -> dict | None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            SELECT id, total_co2, food_co2
            FROM emission_logs
            WHERE user_id = %s AND date = %s
            LIMIT 1
            """,
            (user_id, log_date),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def insert_meal_log(user_id: int | str, log_date, meal_type: str, items_json: str, total_co2: float) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO meal_logs (user_id, date, meal_type, items_json, total_co2)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, log_date, meal_type, items_json, total_co2),
        )
    finally:
        cursor.close()


def upsert_emission_log(user_id: int | str, log_date, delta_food: float) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO emission_logs (user_id, date, food_co2, total_co2)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                food_co2 = food_co2 + VALUES(food_co2),
                total_co2 = total_co2 + VALUES(total_co2)
            """,
            (user_id, log_date, delta_food, delta_food),
        )
    finally:
        cursor.close()
