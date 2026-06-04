from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from pymysql.err import ProgrammingError

DEFAULT_DAILY_GOAL = 10.0
DEFAULT_GLOBAL_AVG = 13.7

_SOURCE_STYLE_BY_CATEGORY = {
    "transport": ("Transport", "#1D9E75"),
    "electricity": ("Electricity", "#378ADD"),
    "food": ("Food", "#EF9F27"),
    "other": ("Other", "#E24B4A"),
}


@dataclass(slots=True)
class DashboardMetricsService:
    account_model: object

    @staticmethod
    def _empty_totals() -> dict[str, float]:
        return {"transport_kg": 0.0, "electricity_kg": 0.0, "food_kg": 0.0, "other_kg": 0.0}

    @staticmethod
    def _coerce_float(value) -> float:
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _bucket_activity_rows(self, rows) -> dict[str, float]:
        totals = self._empty_totals()
        for activity in rows or []:
            category = (activity.get("category") or "").strip().lower()
            amount = self._coerce_float(activity.get("total"))
            if category in _SOURCE_STYLE_BY_CATEGORY:
                totals[f"{category}_kg"] += amount
            else:
                totals["other_kg"] += amount
        return totals

    def get_daily_footprint_totals(self, user_id: int | str, logged_date: date | None = None) -> dict[str, float]:
        reference_date = logged_date or date.today()
        cursor = self.account_model.create_cursor()
        try:
            try:
                cursor.execute(
                    """
                    SELECT transport_kg, electricity_kg, food_kg, other_kg
                    FROM personal_footprint
                    WHERE user_id = %s
                      AND logged_date = %s
                    LIMIT 1
                    """,
                    (user_id, reference_date),
                )
                row = cursor.fetchone() or {}
                totals = self._empty_totals()
                totals["transport_kg"] = self._coerce_float(row.get("transport_kg"))
                totals["electricity_kg"] = self._coerce_float(row.get("electricity_kg"))
                totals["food_kg"] = self._coerce_float(row.get("food_kg"))
                totals["other_kg"] = self._coerce_float(row.get("other_kg"))
                return {key: round(value, 1) for key, value in totals.items()}
            except ProgrammingError as exc:
                if not (exc.args and exc.args[0] == 1146):
                    raise

                cursor.execute(
                    """
                    SELECT category, SUM(co2_kg) AS total
                    FROM user_activity
                    WHERE user_id = %s
                      AND (activity_date = CURDATE() OR (activity_date IS NULL AND DATE(created_at) = CURDATE()))
                    GROUP BY category
                    """,
                    (user_id,),
                )
                return {key: round(value, 1) for key, value in self._bucket_activity_rows(cursor.fetchall()).items()}
        finally:
            cursor.close()

    def get_global_average(self) -> float:
        global_avg = DEFAULT_GLOBAL_AVG
        cursor = self.account_model.create_cursor()
        try:
            try:
                cursor.execute(
                    """
                    SELECT AVG(t.total) AS avg_total FROM (
                        SELECT user_id, SUM(co2_kg) AS total
                        FROM user_activity
                        WHERE activity_date = CURDATE() OR (activity_date IS NULL AND DATE(created_at) = CURDATE())
                        GROUP BY user_id
                    ) t
                    """,
                )
                grow = cursor.fetchone() or {}
                if grow and grow.get("avg_total") is not None:
                    return float(grow.get("avg_total") or global_avg)

                cursor.execute(
                    """
                    SELECT AVG(transport_kg + electricity_kg + food_kg + other_kg) AS avg_total
                    FROM personal_footprint
                    WHERE logged_date = CURDATE()
                    """,
                )
                grow2 = cursor.fetchone() or {}
                if grow2 and grow2.get("avg_total") is not None:
                    return float(grow2.get("avg_total") or global_avg)
            except ProgrammingError:
                pass
            except Exception:
                return global_avg
        finally:
            cursor.close()
        return global_avg

    @staticmethod
    def calculate_ai_score(total_kg, transport_kg, electricity_kg, food_kg, other_kg, daily_goal, global_avg):
        if total_kg <= 0:
            return 100

        reference_kg = max(daily_goal * 4, global_avg * 3)
        emission_ratio = total_kg / reference_kg if reference_kg > 0 else 0.0
        emission_score = 100 - min(80, emission_ratio * 80)

        source_shares = [
            transport_kg / total_kg if total_kg > 0 else 0.0,
            electricity_kg / total_kg if total_kg > 0 else 0.0,
            food_kg / total_kg if total_kg > 0 else 0.0,
            other_kg / total_kg if total_kg > 0 else 0.0,
        ]
        dominant_share = max(source_shares) if source_shares else 0.0
        concentration_penalty = max(0.0, dominant_share - 0.5) * 20

        return round(max(0.0, min(100.0, emission_score - concentration_penalty)))

    @staticmethod
    def _percentage(value: float, total_kg: float) -> float:
        return round((value / total_kg) * 100, 1) if total_kg > 0 else 0.0

    @staticmethod
    def _format_delta_status(delta_value: float, positive_label: str, negative_label: str, neutral_label: str):
        if delta_value > 0:
            return positive_label.format(amount=abs(delta_value)), "#e24b4a"
        if delta_value < 0:
            return negative_label.format(amount=abs(delta_value)), "#1D9E75"
        return neutral_label, "#8ab89a"

    def build_dashboard_context(self, totals: dict[str, float], total_kg: float, global_avg: float | None = None) -> dict[str, object]:
        transport_kg = self._coerce_float(totals.get("transport_kg"))
        electricity_kg = self._coerce_float(totals.get("electricity_kg"))
        food_kg = self._coerce_float(totals.get("food_kg"))
        other_kg = self._coerce_float(totals.get("other_kg"))

        transport_pct = self._percentage(transport_kg, total_kg)
        electricity_pct = self._percentage(electricity_kg, total_kg)
        food_pct = self._percentage(food_kg, total_kg)
        other_pct = self._percentage(other_kg, total_kg)

        sources = [
            ("Transport", transport_kg, "#1D9E75"),
            ("Electricity", electricity_kg, "#378ADD"),
            ("Food", food_kg, "#EF9F27"),
            ("Other", other_kg, "#E24B4A"),
        ]
        biggest_source_name, _, biggest_source_color = max(sources, key=lambda item: item[1])

        daily_goal = DEFAULT_DAILY_GOAL
        goal_status, goal_status_color = self._format_delta_status(
            round(total_kg - daily_goal, 1),
            "▲ {amount:.1f} kg over",
            "▼ {amount:.1f} kg under",
            "On target",
        )

        global_avg = DEFAULT_GLOBAL_AVG if global_avg is None else global_avg
        global_delta_pct = round(((total_kg - global_avg) / global_avg) * 100, 1) if global_avg > 0 else 0.0
        global_status, global_status_color = self._format_delta_status(
            global_delta_pct,
            "{amount:.1f}% above",
            "{amount:.1f}% below",
            "At average",
        )

        return {
            "transport_pct": transport_pct,
            "electricity_pct": electricity_pct,
            "food_pct": food_pct,
            "other_pct": other_pct,
            "biggest_source_name": biggest_source_name,
            "biggest_source_color": biggest_source_color,
            "daily_goal": daily_goal,
            "goal_status": goal_status,
            "goal_status_color": goal_status_color,
            "global_status": global_status,
            "global_status_color": global_status_color,
            "global_avg": global_avg,
        }