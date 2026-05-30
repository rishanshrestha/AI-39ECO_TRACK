"""Food and meal logging helpers."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.extensions import mysql


@dataclass
class FoodItem:
    id: int
    name: str
    emission_factor: Decimal
    category: str
    icon: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "FoodItem":
        return cls(
            id=int(row["id"]),
            name=row["name"],
            emission_factor=Decimal(str(row["emission_factor"])),
            category=row["category"],
            icon=row.get("icon"),
        )

    @staticmethod
    def all() -> list["FoodItem"]:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT id, name, emission_factor, category, icon
                FROM food_items
                ORDER BY category DESC, name
                """
            )
            return [FoodItem.from_row(row) for row in (cursor.fetchall() or [])]
        finally:
            cursor.close()


@dataclass
class MealLog:
    id: int
    user_id: int
    meal_type: str
    log_date: date
    total_co2: Decimal
    is_vegan: bool


@dataclass
class MealLogItem:
    id: int
    meal_log_id: int
    food_item_id: int
    grams: Decimal
    co2_contribution: Decimal


def get_today_emission_total(user_id: int | str) -> Decimal:
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT COALESCE(total_kg, transport_kg + food_kg + electricity_kg) AS total_kg
            FROM emission_logs
            WHERE user_id = %s AND log_date = CURDATE()
            LIMIT 1
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {}
        return Decimal(str(row.get("total_kg") or 0))
    finally:
        cursor.close()
