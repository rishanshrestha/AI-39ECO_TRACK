"""Monthly trends data access helpers."""
from __future__ import annotations

from calendar import month_abbr
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape
from statistics import fmean
from typing import Any

from app.extensions import mysql

CATEGORIES: tuple[str, ...] = ("transport", "electricity", "food", "other")
CATEGORY_LABELS = {
    "transport": "Transport",
    "electricity": "Electricity",
    "food": "Food",
    "other": "Other",
}
PERIOD_MONTHS = {
    "3m": 3,
    "6m": 6,
    "1y": 12,
}


def create_cursor():
    return mysql.connection.cursor()


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}


def _first_available(columns: set[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _date_expr(columns: set[str], candidates: tuple[str, ...], fallback_date_columns: tuple[str, ...] = ()) -> str | None:
    column = _first_available(columns, candidates)
    if column:
        if column in {"activity_date", "log_date", "trip_date", "date"}:
            return column
        return f"DATE({column})"

    fallback = _first_available(columns, fallback_date_columns)
    if fallback:
        if fallback.startswith("DATE("):
            return fallback
        return f"DATE({fallback})"
    return None


def _month_start(value: date) -> date:
    return value.replace(day=1)


def _add_months(value: date, months: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + months
    year = month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


def _month_label(year: int, month: int) -> str:
    return f"{month_abbr[month]} {year}"


def _svg_text(value: Any) -> str:
    return escape(str(value))


def _build_main_chart_svg(rows: list[dict[str, Any]], goal_kg: float) -> str:
    width = 1000
    height = 320
    left = 56
    right = 24
    top = 28
    bottom = 54
    plot_width = width - left - right
    plot_height = height - top - bottom
    values = [float(row["total_kg"]) for row in rows] + [float(goal_kg)]
    max_value = max(values) if values else 1.0
    max_value = max(max_value, 1.0)
    scale = plot_height / (max_value * 1.15)

    def y(value: float) -> float:
        return top + plot_height - (float(value) * scale)

    def x(index: int) -> float:
        if len(rows) <= 1:
            return left + plot_width / 2
        return left + (plot_width * index / (len(rows) - 1))

    grid_steps = 4
    grid_lines = []
    for idx in range(grid_steps + 1):
        value = (max_value / grid_steps) * idx
        yy = y(value)
        grid_lines.append(
            f'<line x1="{left}" y1="{yy:.1f}" x2="{width - right}" y2="{yy:.1f}" />'
            f'<text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end">{value:.0f}</text>'
        )

    total_points = []
    goal_points = []
    labels = []
    for idx, row in enumerate(rows):
        px = x(idx)
        total_y = y(float(row["total_kg"]))
        goal_y = y(goal_kg)
        total_points.append(f"{px:.1f},{total_y:.1f}")
        goal_points.append(f"{px:.1f},{goal_y:.1f}")
        labels.append(
            f'<text x="{px:.1f}" y="{height - 14}" text-anchor="middle">{_svg_text(row["short_label"])}</text>'
        )

    total_path = "M " + " L ".join(total_points) if total_points else ""
    goal_path = "M " + " L ".join(goal_points) if goal_points else ""

    point_circles = []
    for idx, row in enumerate(rows):
        px = x(idx)
        py = y(float(row["total_kg"]))
        point_circles.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" />')

    return f"""
    <svg class="chart-fallback-svg" viewBox="0 0 {width} {height}" role="img" aria-label="Monthly trend fallback chart" preserveAspectRatio="none">
      <defs>
        <linearGradient id="mainChartFill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stop-color="#2dd36f" stop-opacity="0.34" />
          <stop offset="100%" stop-color="#2dd36f" stop-opacity="0.04" />
        </linearGradient>
      </defs>
      <rect class="chart-bg" x="0" y="0" width="{width}" height="{height}" rx="18" ry="18" />
      <g class="chart-grid">{''.join(grid_lines)}</g>
      <path class="chart-area" d="{total_path} L {width - right},{height - bottom} L {left},{height - bottom} Z" />
      <path class="chart-goal" d="{goal_path}" />
      <path class="chart-line" d="{total_path}" />
      <g class="chart-points">{''.join(point_circles)}</g>
      <g class="chart-labels">{''.join(labels)}</g>
    </svg>
    """


def _build_source_chart_svg(rows: list[dict[str, Any]]) -> str:
    width = 1000
    height = 260
    left = 56
    right = 24
    top = 24
    bottom = 42
    plot_width = width - left - right
    plot_height = height - top - bottom
    max_total = max((float(row["total_kg"]) for row in rows), default=1.0)
    max_total = max(max_total, 1.0)

    def x(index: int) -> float:
        if len(rows) <= 1:
            return left + plot_width / 2
        return left + (plot_width * index / (len(rows) - 1))

    bar_width = 34 if len(rows) > 1 else 46
    colors = {
        "transport": "#2dd36f",
        "electricity": "#38bdf8",
        "food": "#f59e0b",
        "other": "#fb7185",
    }
    pieces = []
    labels = []
    for idx, row in enumerate(rows):
        total = float(row["total_kg"]) or 1.0
        px = x(idx) - bar_width / 2
        current_top = top + plot_height
        segment_group = []
        for category in CATEGORIES:
            segment_value = float(row[f"{category}_kg"])
            segment_height = max(1.5, (segment_value / max_total) * plot_height)
            current_top -= segment_height
            segment_group.append(
                f'<rect x="{px:.1f}" y="{current_top:.1f}" width="{bar_width}" height="{segment_height:.1f}" rx="6" ry="6" fill="{colors[category]}" />'
            )
        pieces.append(f'<g class="stacked-bar">{"".join(segment_group)}</g>')
        labels.append(f'<text x="{x(idx):.1f}" y="{height - 12}" text-anchor="middle">{_svg_text(row["short_label"])}</text>')

    return f"""
    <svg class="chart-fallback-svg" viewBox="0 0 {width} {height}" role="img" aria-label="Source breakdown fallback chart" preserveAspectRatio="none">
      <rect class="chart-bg" x="0" y="0" width="{width}" height="{height}" rx="18" ry="18" />
      <g class="chart-grid">
        <line x1="{left}" y1="{top + plot_height:.1f}" x2="{width - right}" y2="{top + plot_height:.1f}" />
      </g>
      {''.join(pieces)}
      <g class="chart-labels">{''.join(labels)}</g>
    </svg>
    """


def _build_change_chart_svg(rows: list[dict[str, Any]]) -> str:
    width = 1000
    height = 260
    left = 56
    right = 24
    top = 24
    bottom = 42
    plot_width = width - left - right
    plot_height = height - top - bottom
    deltas = [float(rows[idx]["total_kg"]) - float(rows[idx - 1]["total_kg"]) for idx in range(1, len(rows))]
    max_abs = max((abs(value) for value in deltas), default=1.0)
    max_abs = max(max_abs, 1.0)

    def x(index: int) -> float:
        if len(deltas) <= 1:
            return left + plot_width / 2
        return left + (plot_width * index / (len(deltas) - 1))

    zero_y = top + plot_height / 2
    bar_width = 36 if len(deltas) > 1 else 48
    pieces = []
    labels = []
    for idx, delta in enumerate(deltas):
        px = x(idx) - bar_width / 2
        bar_height = max(2.0, abs(delta) / max_abs * (plot_height / 2 - 6))
        if delta >= 0:
            y_pos = zero_y - bar_height
            color = "#ef4444"
        else:
            y_pos = zero_y
            color = "#2dd36f"
        pieces.append(
            f'<rect x="{px:.1f}" y="{y_pos:.1f}" width="{bar_width}" height="{bar_height:.1f}" rx="6" ry="6" fill="{color}" />'
        )
        labels.append(f'<text x="{x(idx):.1f}" y="{height - 12}" text-anchor="middle">{_svg_text(rows[idx + 1]["short_label"])}</text>')

    return f"""
    <svg class="chart-fallback-svg" viewBox="0 0 {width} {height}" role="img" aria-label="Month over month fallback chart" preserveAspectRatio="none">
      <rect class="chart-bg" x="0" y="0" width="{width}" height="{height}" rx="18" ry="18" />
      <g class="chart-grid">
        <line x1="{left}" y1="{zero_y:.1f}" x2="{width - right}" y2="{zero_y:.1f}" />
      </g>
      {''.join(pieces)}
      <g class="chart-labels">{''.join(labels)}</g>
    </svg>
    """


def _normalize_period(period: str | None) -> str:
    key = str(period or "6m").strip().lower()
    return key if key in PERIOD_MONTHS else "6m"


def _period_window(period: str | None) -> tuple[str, int, date, date]:
    period_key = _normalize_period(period)
    month_count = PERIOD_MONTHS[period_key]
    end_month = _month_start(date.today())
    start_month = _add_months(end_month, -(month_count - 1))
    return period_key, month_count, start_month, end_month


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except (TypeError, ValueError):
        return float(default)


def _month_bounds(value: date) -> tuple[date, date]:
    start = _month_start(value)
    return start, _add_months(start, 1)


def _sum_in_range(cursor, table_name: str, date_expression: str, user_id: int, start: date, end: date, where_clause: str = "") -> float:
    sql = f"""
        SELECT COALESCE(SUM(co2_kg), 0) AS total
        FROM {table_name}
        WHERE user_id = %s
          AND {date_expression} >= %s
          AND {date_expression} < %s
    """
    if where_clause:
        sql += f" AND ({where_clause})"
    cursor.execute(sql, (user_id, start, end))
    row = cursor.fetchone() or {}
    return _to_float(row.get("total"))


def _has_rows_in_range(cursor, table_name: str, date_expression: str, user_id: int, start: date, end: date, where_clause: str = "") -> bool:
    sql = f"""
        SELECT 1
        FROM {table_name}
        WHERE user_id = %s
          AND {date_expression} >= %s
          AND {date_expression} < %s
    """
    if where_clause:
        sql += f" AND ({where_clause})"
    sql += " LIMIT 1"
    cursor.execute(sql, (user_id, start, end))
    return cursor.fetchone() is not None


def _fetch_goal_kg(cursor, user_id: int) -> float:
    if _table_exists(cursor, "user_goals"):
        goal_columns = _table_columns(cursor, "user_goals")
        goal_field = _first_available(goal_columns, ("monthly_goal_kg", "goal_kg"))
        if goal_field:
            cursor.execute(
                f"SELECT COALESCE({goal_field}, 270) AS goal_kg FROM user_goals WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            goal = row.get("goal_kg")
            if goal is not None:
                return _to_float(goal, 270.0)

    if _table_exists(cursor, "users"):
        user_columns = _table_columns(cursor, "users")
        goal_field = _first_available(user_columns, ("monthly_goal_kg", "goal_kg"))
        if goal_field:
            cursor.execute(
                f"SELECT COALESCE({goal_field}, 270) AS goal_kg FROM users WHERE id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            goal = row.get("goal_kg")
            if goal is not None:
                return _to_float(goal, 270.0)

    return 270.0


def _raw_month_totals(cursor, user_id: int, month_value: date) -> dict[str, float]:
    start, end = _month_bounds(month_value)
    totals = {category: 0.0 for category in CATEGORIES}

    if _table_exists(cursor, "transport_logs"):
        columns = _table_columns(cursor, "transport_logs")
        date_expr = _date_expr(columns, ("trip_date", "date", "logged_at", "created_at"))
        if date_expr:
            totals["transport"] = _sum_in_range(cursor, "transport_logs", date_expr, user_id, start, end)
    if totals["transport"] <= 0 and _table_exists(cursor, "emission_logs"):
        columns = _table_columns(cursor, "emission_logs")
        if "transport_kg" in columns:
            cursor.execute(
                """
                SELECT COALESCE(SUM(transport_kg), 0) AS total
                FROM emission_logs
                WHERE user_id = %s AND log_date >= %s AND log_date < %s
                """,
                (user_id, start, end),
            )
            row = cursor.fetchone() or {}
            totals["transport"] = _to_float(row.get("total"))

    if _table_exists(cursor, "electricity_logs"):
        columns = _table_columns(cursor, "electricity_logs")
        date_expr = _date_expr(columns, ("logged_at", "created_at"))
        if date_expr:
            totals["electricity"] = _sum_in_range(cursor, "electricity_logs", date_expr, user_id, start, end)
    if totals["electricity"] <= 0 and _table_exists(cursor, "emission_logs"):
        columns = _table_columns(cursor, "emission_logs")
        if "electricity_kg" in columns:
            cursor.execute(
                """
                SELECT COALESCE(SUM(electricity_kg), 0) AS total
                FROM emission_logs
                WHERE user_id = %s AND log_date >= %s AND log_date < %s
                """,
                (user_id, start, end),
            )
            row = cursor.fetchone() or {}
            totals["electricity"] = _to_float(row.get("total"))

    if _table_exists(cursor, "meal_logs"):
        columns = _table_columns(cursor, "meal_logs")
        date_expr = _date_expr(columns, ("log_date", "created_at"))
        if date_expr and "total_co2" in columns:
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(total_co2), 0) AS total
                FROM meal_logs
                WHERE user_id = %s
                  AND {date_expr} >= %s
                  AND {date_expr} < %s
                """,
                (user_id, start, end),
            )
            row = cursor.fetchone() or {}
            totals["food"] = _to_float(row.get("total"))
    if totals["food"] <= 0 and _table_exists(cursor, "user_activity"):
        columns = _table_columns(cursor, "user_activity")
        date_expr = _date_expr(columns, ("activity_date", "created_at"))
        if date_expr and "category" in columns:
            if _has_rows_in_range(cursor, "user_activity", date_expr, user_id, start, end, "LOWER(category) = 'food'"):
                cursor.execute(
                    f"""
                    SELECT COALESCE(SUM(co2_kg), 0) AS total
                    FROM user_activity
                    WHERE user_id = %s
                      AND {date_expr} >= %s
                      AND {date_expr} < %s
                      AND LOWER(category) = 'food'
                    """,
                    (user_id, start, end),
                )
                row = cursor.fetchone() or {}
                totals["food"] = _to_float(row.get("total"))
    if _table_exists(cursor, "user_activity"):
        columns = _table_columns(cursor, "user_activity")
        date_expr = _date_expr(columns, ("activity_date", "created_at"))
        if date_expr and "category" in columns:
            if _has_rows_in_range(
                cursor,
                "user_activity",
                date_expr,
                user_id,
                start,
                end,
                "LOWER(category) NOT IN ('transport', 'electricity', 'food')",
            ):
                cursor.execute(
                    f"""
                    SELECT LOWER(category) AS category, COALESCE(SUM(co2_kg), 0) AS total
                    FROM user_activity
                    WHERE user_id = %s
                      AND {date_expr} >= %s
                      AND {date_expr} < %s
                      AND LOWER(category) NOT IN ('transport', 'electricity', 'food')
                    GROUP BY LOWER(category)
                    """,
                    (user_id, start, end),
                )
                for row in cursor.fetchall() or []:
                    category = str(row.get("category") or "").lower()
                    if category in totals:
                        totals[category] = max(totals[category], _to_float(row.get("total")))

    if totals["other"] <= 0 and _table_exists(cursor, "emission_logs"):
        columns = _table_columns(cursor, "emission_logs")
        other_amount = _first_available(columns, ("other_kg", "other_co2", "other", "co2_kg"))
        date_expr = _date_expr(columns, ("log_date", "date", "created_at"))
        if date_expr and other_amount:
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(`{other_amount}`), 0) AS total
                FROM emission_logs
                WHERE user_id = %s
                  AND {date_expr} >= %s
                  AND {date_expr} < %s
                """,
                (user_id, start, end),
            )
            row = cursor.fetchone() or {}
            totals["other"] = _to_float(row.get("total"))
    if totals["other"] <= 0 and _table_exists(cursor, "user_activity"):
        columns = _table_columns(cursor, "user_activity")
        date_expr = _date_expr(columns, ("activity_date", "created_at"))
        if date_expr and "category" in columns:
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND {date_expr} >= %s
                  AND {date_expr} < %s
                  AND LOWER(category) NOT IN ('transport', 'electricity', 'food')
                """,
                (user_id, start, end),
            )
            row = cursor.fetchone() or {}
            totals["other"] = _to_float(row.get("total"))

    totals["food"] = max(0.0, totals["food"])
    totals["other"] = max(0.0, totals["other"])
    return totals


def _upsert_monthly_cache(cursor, user_id: int, month_value: date, totals: dict[str, float], goal_kg: float) -> None:
    if _table_exists(cursor, "monthly_emissions"):
        rows = [
            (user_id, month_value.year, month_value.month, category, _to_float(totals.get(category)))
            for category in CATEGORIES
        ]
        cursor.executemany(
            """
            INSERT INTO monthly_emissions (user_id, year, month, category, co2_kg)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE co2_kg = VALUES(co2_kg)
            """,
            rows,
        )

    if _table_exists(cursor, "monthly_summaries"):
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
                month_value.year,
                month_value.month,
                _to_float(totals.get("transport")),
                _to_float(totals.get("food")),
                _to_float(totals.get("electricity")),
                round(sum(_to_float(totals.get(category)) for category in CATEGORIES), 4),
                _to_float(goal_kg, 270.0),
            ),
        )

    if _table_exists(cursor, "user_goals"):
        goal_columns = _table_columns(cursor, "user_goals")
        if "monthly_goal_kg" in goal_columns:
            cursor.execute(
                """
                INSERT INTO user_goals (user_id, monthly_goal_kg)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE monthly_goal_kg = VALUES(monthly_goal_kg)
                """,
                (user_id, _to_float(goal_kg, 270.0)),
            )
    elif _table_exists(cursor, "users"):
        user_columns = _table_columns(cursor, "users")
        if "monthly_goal_kg" in user_columns:
            cursor.execute("UPDATE users SET monthly_goal_kg = %s WHERE id = %s", (_to_float(goal_kg, 270.0), user_id))

    mysql.connection.commit()


def refresh_monthly_summary(user_id, year, month) -> None:
    month_value = date(int(year), int(month), 1)
    cursor = create_cursor()
    try:
        goal_kg = _fetch_goal_kg(cursor, int(user_id))
        totals = _raw_month_totals(cursor, int(user_id), month_value)
        _upsert_monthly_cache(cursor, int(user_id), month_value, totals, goal_kg)
    finally:
        cursor.close()


def sync_emission_logs_for_date(user_id, log_date) -> None:
    parsed_log_date = log_date
    if isinstance(log_date, str):
        parsed_log_date = datetime.strptime(log_date, "%Y-%m-%d").date()
    elif isinstance(log_date, datetime):
        parsed_log_date = log_date.date()
    elif not isinstance(log_date, date):
        raise ValueError("log_date must be a date, datetime, or YYYY-MM-DD string")

    refresh_monthly_summary(user_id, parsed_log_date.year, parsed_log_date.month)


def _fetch_cached_month_rows(cursor, user_id: int, start_month: date, end_month: date) -> dict[tuple[int, int], dict[str, float]]:
    if not _table_exists(cursor, "monthly_emissions"):
        return _fetch_summary_month_rows(cursor, user_id, start_month, end_month)

    cursor.execute(
        """
        SELECT year, month, category, COALESCE(SUM(co2_kg), 0) AS total
        FROM monthly_emissions
        WHERE user_id = %s
          AND ((year > %s) OR (year = %s AND month >= %s))
          AND ((year < %s) OR (year = %s AND month <= %s))
        GROUP BY year, month, category
        ORDER BY year, month, category
        """,
        (
            user_id,
            start_month.year,
            start_month.year,
            start_month.month,
            end_month.year,
            end_month.year,
            end_month.month,
        ),
    )

    month_rows: dict[tuple[int, int], dict[str, float]] = defaultdict(lambda: {category: 0.0 for category in CATEGORIES})
    for row in cursor.fetchall() or []:
        key = (int(row.get("year") or 0), int(row.get("month") or 0))
        category = str(row.get("category") or "").lower()
        if category in CATEGORIES:
            month_rows[key][category] = _to_float(row.get("total"))

    if month_rows:
        return dict(month_rows)
    return _fetch_summary_month_rows(cursor, user_id, start_month, end_month)


def _fetch_summary_month_rows(cursor, user_id: int, start_month: date, end_month: date) -> dict[tuple[int, int], dict[str, float]]:
    if not _table_exists(cursor, "monthly_summaries"):
        return {}

    cursor.execute(
        """
        SELECT year, month, COALESCE(transport_kg, 0) AS transport_kg,
               COALESCE(electricity_kg, 0) AS electricity_kg,
               COALESCE(food_kg, 0) AS food_kg,
               COALESCE(total_kg, 0) AS total_kg
        FROM monthly_summaries
        WHERE user_id = %s
          AND ((year > %s) OR (year = %s AND month >= %s))
          AND ((year < %s) OR (year = %s AND month <= %s))
        ORDER BY year, month
        """,
        (
            user_id,
            start_month.year,
            start_month.year,
            start_month.month,
            end_month.year,
            end_month.year,
            end_month.month,
        ),
    )

    month_rows: dict[tuple[int, int], dict[str, float]] = {}
    for row in cursor.fetchall() or []:
        key = (int(row.get("year") or 0), int(row.get("month") or 0))
        transport = _to_float(row.get("transport_kg"))
        electricity = _to_float(row.get("electricity_kg"))
        food = _to_float(row.get("food_kg"))
        total = _to_float(row.get("total_kg"))
        month_rows[key] = {
            "transport": transport,
            "electricity": electricity,
            "food": food,
            "other": max(0.0, total - transport - electricity - food),
        }
    return dict(month_rows)


def _fetch_daily_month_rows(cursor, user_id: int, start_month: date, end_month: date) -> dict[tuple[int, int], dict[str, float]]:
    if not _table_exists(cursor, "daily_emissions"):
        return {}

    cursor.execute(
        """
        SELECT
            YEAR(`date`) AS year,
            MONTH(`date`) AS month,
            COALESCE(SUM(transport_kg), 0) AS transport_kg,
            COALESCE(SUM(electricity_kg), 0) AS electricity_kg,
            COALESCE(SUM(food_kg), 0) AS food_kg,
            COALESCE(SUM(other_kg), 0) AS other_kg
        FROM daily_emissions
        WHERE user_id = %s
          AND `date` >= %s
          AND `date` < DATE_ADD(%s, INTERVAL 1 MONTH)
        GROUP BY YEAR(`date`), MONTH(`date`)
        ORDER BY year, month
        """,
        (user_id, start_month, end_month),
    )

    month_rows: dict[tuple[int, int], dict[str, float]] = {}
    for row in cursor.fetchall() or []:
        key = (int(row.get("year") or 0), int(row.get("month") or 0))
        transport = _to_float(row.get("transport_kg"))
        electricity = _to_float(row.get("electricity_kg"))
        food = _to_float(row.get("food_kg"))
        other = _to_float(row.get("other_kg"))
        month_rows[key] = {
            "transport": transport,
            "electricity": electricity,
            "food": food,
            "other": other,
        }
    return month_rows


def _assemble_rows(
    cursor,
    user_id: int,
    period: str | None,
) -> dict[str, Any]:
    period_key, period_months, start_month, end_month = _period_window(period)
    goal_kg = _fetch_goal_kg(cursor, user_id)
    cached_rows = _fetch_cached_month_rows(cursor, user_id, start_month, end_month)
    daily_rows = _fetch_daily_month_rows(cursor, user_id, start_month, end_month)

    rows: list[dict[str, Any]] = []
    for offset in range(period_months):
        month_value = _add_months(start_month, offset)
        month_key = (month_value.year, month_value.month)
        month_totals = daily_rows.get(month_key)
        if month_totals is None or (
            sum(_to_float(month_totals.get(category)) for category in CATEGORIES) <= 0
            and cached_rows.get(month_key)
        ):
            month_totals = cached_rows.get(month_key)
        if month_totals is None:
            month_totals = _raw_month_totals(cursor, user_id, month_value)

        totals = {category: round(_to_float(month_totals.get(category)), 2) for category in CATEGORIES}
        total_kg = round(sum(totals.values()), 2)
        goal_delta = round(total_kg - goal_kg, 2)
        rows.append(
            {
                "year": month_value.year,
                "month": month_value.month,
                "date": month_value.isoformat(),
                "month_label": _month_label(month_value.year, month_value.month),
                "short_label": month_abbr[month_value.month],
                "transport_kg": totals["transport"],
                "electricity_kg": totals["electricity"],
                "food_kg": totals["food"],
                "other_kg": totals["other"],
                "total_kg": total_kg,
                "goal_kg": round(goal_kg, 2),
                "goal_delta_kg": goal_delta,
                "goal_status": "under" if goal_delta <= 0 else "over",
            }
        )

    return {
        "period": period_key,
        "period_months": period_months,
        "start_month": start_month,
        "end_month": end_month,
        "goal_kg": round(goal_kg, 2),
        "rows": rows,
    }


def build_monthly_trends_report(user_id: int, period: str | None = "6m") -> dict[str, Any]:
    cursor = create_cursor()
    try:
        assembled = _assemble_rows(cursor, int(user_id), period)
    finally:
        cursor.close()

    rows = assembled["rows"]
    goal_kg = assembled["goal_kg"]
    period_key = assembled["period"]
    period_months = assembled["period_months"]
    period_label = {
        "3m": "3M",
        "6m": "6M",
        "1y": "1Y",
    }[period_key]

    has_data = any(row["total_kg"] > 0 for row in rows)
    latest = rows[-1] if rows else None
    previous = rows[-2] if len(rows) >= 2 else None
    first_three = rows[-3:] if len(rows) >= 3 else rows[:]

    monthly_totals = [float(row["total_kg"]) for row in rows]
    average_kg = round(fmean(monthly_totals), 1) if monthly_totals else 0.0
    best_row = min(rows, key=lambda row: float(row["total_kg"])) if rows else None

    if latest:
        goal_delta_kg = round(float(latest["total_kg"]) - goal_kg, 1)
        goal_delta_pct = round((goal_delta_kg / goal_kg) * 100, 1) if goal_kg else 0.0
        goal_direction = "under" if goal_delta_kg <= 0 else "over"
        goal_message = (
            f"{abs(goal_delta_kg):.1f} kg under your {goal_kg:.0f} kg goal"
            if goal_direction == "under"
            else f"{abs(goal_delta_kg):.1f} kg over your {goal_kg:.0f} kg goal"
        )
    else:
        goal_delta_kg = 0.0
        goal_delta_pct = 0.0
        goal_direction = "under"
        goal_message = f"0.0 kg under your {goal_kg:.0f} kg goal"

    if previous and float(previous["total_kg"]) > 0:
        month_delta_kg = round(float(latest["total_kg"]) - float(previous["total_kg"]), 1)
        month_delta_pct = round((month_delta_kg / float(previous["total_kg"])) * 100, 1)
    elif latest:
        month_delta_kg = round(float(latest["total_kg"]), 1)
        month_delta_pct = 100.0 if month_delta_kg > 0 else 0.0
    else:
        month_delta_kg = 0.0
        month_delta_pct = 0.0

    trend_direction = "down" if month_delta_kg <= 0 else "up"
    trend_message = (
        f"↓ {abs(month_delta_pct):.1f}% vs previous month"
        if trend_direction == "down"
        else f"↑ {abs(month_delta_pct):.1f}% vs previous month"
    )

    best_streak = 0
    current_streak = 0
    for row in rows:
        if float(row["total_kg"]) <= goal_kg:
            current_streak += 1
            best_streak = max(best_streak, current_streak)
        else:
            current_streak = 0

    biggest_drop: dict[str, Any] | None = None
    for idx in range(1, len(rows)):
        change = round(float(rows[idx]["total_kg"]) - float(rows[idx - 1]["total_kg"]), 1)
        if change < 0 and (biggest_drop is None or change < float(biggest_drop["delta_kg"])):
            biggest_drop = {
                "month_label": rows[idx]["month_label"],
                "delta_kg": change,
                "delta_pct": round((change / float(rows[idx - 1]["total_kg"])) * 100, 1) if float(rows[idx - 1]["total_kg"]) else 0.0,
                "previous_month_label": rows[idx - 1]["month_label"],
            }

    if not biggest_drop and len(rows) >= 2:
        biggest_drop = {
            "month_label": rows[-1]["month_label"],
            "delta_kg": round(float(rows[-1]["total_kg"]) - float(rows[-2]["total_kg"]), 1),
            "delta_pct": round(((float(rows[-1]["total_kg"]) - float(rows[-2]["total_kg"])) / float(rows[-2]["total_kg"])) * 100, 1) if float(rows[-2]["total_kg"]) else 0.0,
            "previous_month_label": rows[-2]["month_label"],
        }

    recent_window = monthly_totals[-3:] if len(monthly_totals) >= 3 else monthly_totals[:]
    recent_average = fmean(recent_window) if recent_window else 0.0
    if latest and goal_kg:
        if latest["total_kg"] <= goal_kg and recent_average <= goal_kg and trend_direction == "down":
            forecast_status = "On track"
            forecast_note = "Latest months are staying under the monthly goal."
        elif latest["total_kg"] <= goal_kg * 1.05 and trend_direction == "down":
            forecast_status = "Improving"
            forecast_note = "The trend is easing and still close to goal."
        elif latest["total_kg"] > goal_kg or recent_average > goal_kg:
            forecast_status = "Above goal pace"
            forecast_note = "The current pace is running above the monthly goal."
        else:
            forecast_status = "Watch closely"
            forecast_note = "Small changes in the next month will matter."
    else:
        forecast_status = "Need more data"
        forecast_note = "Add a few more months to unlock a stronger forecast."

    charts = {
        "main": {
            "labels": [row["month_label"] for row in rows],
            "values": [round(float(row["total_kg"]), 2) for row in rows],
            "goal": [round(goal_kg, 2) for _ in rows],
            "goal_value": round(goal_kg, 2),
        },
        "source": {
            "labels": [row["month_label"] for row in rows],
            "series": {category: [round(float(row[f"{category}_kg"]), 2) for row in rows] for category in CATEGORIES},
        },
        "change": {
            "labels": [row["month_label"] for row in rows[1:]],
            "deltas": [round(float(rows[idx]["total_kg"]) - float(rows[idx - 1]["total_kg"]), 2) for idx in range(1, len(rows))],
            "delta_pct": [
                round(((float(rows[idx]["total_kg"]) - float(rows[idx - 1]["total_kg"])) / float(rows[idx - 1]["total_kg"])) * 100, 1)
                if float(rows[idx - 1]["total_kg"]) else 0.0
                for idx in range(1, len(rows))
            ],
        },
        "category_totals": {
            category: round(sum(float(row[f"{category}_kg"]) for row in rows), 2)
            for category in CATEGORIES
        },
        "fallback": {
            "main": _build_main_chart_svg(rows, goal_kg),
            "source": _build_source_chart_svg(rows),
            "change": _build_change_chart_svg(rows),
        },
    }

    report = {
        "period": period_key,
        "period_label": period_label,
        "period_months": period_months,
        "months_count": len(rows),
        "has_data": has_data,
        "has_change_data": len(rows) >= 2,
        "goal_kg": round(goal_kg, 2),
        "rows": rows,
        "summary": {
            "latest_month_label": latest["month_label"] if latest else "--",
            "latest_total_kg": round(float(latest["total_kg"]) if latest else 0.0, 1),
            "average_kg": average_kg,
            "best_month_label": best_row["month_label"] if best_row else "--",
            "best_month_total_kg": round(float(best_row["total_kg"]) if best_row else 0.0, 1),
            "goal_delta_kg": round(goal_delta_kg, 1),
            "goal_delta_pct": goal_delta_pct,
            "goal_direction": goal_direction,
            "goal_message": goal_message,
            "month_delta_kg": round(month_delta_kg, 1),
            "month_delta_pct": round(month_delta_pct, 1),
            "trend_direction": trend_direction,
            "trend_message": trend_message,
            "best_streak": best_streak,
            "best_streak_message": f"{best_streak} month{'s' if best_streak != 1 else ''} under goal" if best_streak else "No under-goal streak yet",
            "biggest_drop": biggest_drop,
            "forecast_status": forecast_status,
            "forecast_note": forecast_note,
            "latest_recent_average": round(recent_average, 1),
        },
        "charts": charts,
    }
    return report


def get_monthly_summaries(user_id, limit=6):
    report = build_monthly_trends_report(int(user_id), "1y")
    rows = report.get("rows", [])[-int(limit):]
    output = []
    for row in rows:
        output.append(
            {
                "year": int(row["year"]),
                "month": int(row["month"]),
                "transport_kg": float(row["transport_kg"] or 0),
                "food_kg": float(row["food_kg"] or 0),
                "electricity_kg": float(row["electricity_kg"] or 0),
                "other_kg": float(row["other_kg"] or 0),
                "total_kg": float(row["total_kg"] or 0),
                "goal_kg": float(row["goal_kg"] or 0),
                "month_label": str(row["month_label"]),
            }
        )
    return output
