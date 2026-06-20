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
    meal_group: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "FoodItem":
        return cls(
            id=int(row["id"]),
            name=row["name"],
            emission_factor=Decimal(str(row["emission_factor"])),
            category=row["category"],
            icon=row.get("icon"),
            meal_group=row.get("meal_group"),
        )

    @staticmethod
    def all() -> list["FoodItem"]:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT id, name, emission_factor, category, icon, meal_group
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
        cursor.execute("SHOW COLUMNS FROM emission_logs")
        columns = {row["Field"] for row in (cursor.fetchall() or [])}

        total_expr = None
        if "total_kg" in columns:
            total_expr = "total_kg"
        elif "total_co2" in columns:
            total_expr = "total_co2"
        elif {"transport_kg", "food_kg", "electricity_kg"}.issubset(columns):
            total_expr = "transport_kg + food_kg + electricity_kg"
        elif "food_kg" in columns:
            total_expr = "food_kg"
        elif "food_co2" in columns:
            total_expr = "food_co2"

        if not total_expr:
            return Decimal("0")

        where_parts = ["user_id = %s"]
        order_by = ""
        if "log_date" in columns:
            where_parts.append("log_date = CURDATE()")
            order_by = "ORDER BY log_date DESC"
        elif "date" in columns:
            where_parts.append("date = CURDATE()")
            order_by = "ORDER BY date DESC"
        elif "created_at" in columns:
            where_parts.append("DATE(created_at) = CURDATE()")
            order_by = "ORDER BY created_at DESC"

        cursor.execute(
            f"""
            SELECT COALESCE({total_expr}, 0) AS total_kg
            FROM emission_logs
            WHERE {" AND ".join(where_parts)}
            {order_by}
            LIMIT 1
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {}
        return Decimal(str(row.get("total_kg") or 0))
    finally:
        cursor.close()
