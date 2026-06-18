from __future__ import annotations

from datetime import date, timedelta

from app.extensions import mysql
from app.models.base_model import BaseModel


class SimulatorModel(BaseModel):
    """Read-only access to seven-day average emissions."""

    def _sum_last_7_days(self, cursor, table_name: str, date_expr: str, co2_column: str, user_id: int) -> float:
        try:
            start_day = date.today() - timedelta(days=6)
            end_day = date.today()
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(day_total), 0) AS total_kg
                FROM (
                    SELECT DATE({date_expr}) AS activity_day, COALESCE(SUM({co2_column}), 0) AS day_total
                    FROM {table_name}
                    WHERE user_id = %s
                      AND DATE({date_expr}) BETWEEN %s AND %s
                    GROUP BY DATE({date_expr})
                ) AS daily_totals
                """,
                (user_id, start_day, end_day),
            )
            row = cursor.fetchone()
            return float(row[0] if row and row[0] is not None else 0.0)
        except Exception:
            return 0.0

    def get_user_averages(self, user_id: int) -> dict[str, float]:
        cursor = mysql.connection.cursor()
        try:
            transport_total = self._sum_last_7_days(
                cursor,
                "transport_logs",
                "COALESCE(trip_date, `date`, DATE(logged_at), DATE(created_at))",
                "co2_kg",
                user_id,
            )
            food_total = self._sum_last_7_days(
                cursor,
                "meal_logs",
                "log_date",
                "total_co2",
                user_id,
            )git commit -m "feat:integrating route and database in simulator:"
            electricity_total = self._sum_last_7_days(
                cursor,
                "electricity_logs",
                "DATE(logged_at)",
                "co2_kg",
                user_id,
            )

            divisor = 7.0
            return {
                "transport_kg": round(transport_total / divisor, 4),
                "food_kg": round(food_total / divisor, 4),
                "electricity_kg": round(electricity_total / divisor, 4),
            }
        finally:
            cursor.close()
