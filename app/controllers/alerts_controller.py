from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from flask import jsonify, render_template

from app.extensions import mysql


_ALERTS_READY = False


def _scalar(cur, query: str, params: tuple = ()) -> float:
    cur.execute(query, params)
    row = cur.fetchone()
    if isinstance(row, dict):
        value = next(iter(row.values()), 0)
    elif row:
        value = row[0]
    else:
        value = 0
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _ensure_alerts_table() -> None:
    global _ALERTS_READY
    if _ALERTS_READY:
        return

    cur = mysql.connection.cursor()
    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                severity ENUM('high', 'medium', 'low', 'info') NOT NULL,
                category ENUM('transport', 'electricity', 'food', 'aqi', 'compliance', 'system', 'emission') NOT NULL,
                source VARCHAR(100),
                is_read BOOLEAN DEFAULT FALSE,
                is_resolved BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_alerts_user_created (user_id, created_at),
                CONSTRAINT fk_alerts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        cur.execute("SHOW COLUMNS FROM alerts")
        columns = {str(row["Field"]).lower() for row in (cur.fetchall() or [])}

        if "user_id" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN user_id INT NULL AFTER id")
        if "title" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN title VARCHAR(255) NOT NULL DEFAULT 'Alert'")
        if "description" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN description TEXT NULL")
        if "severity" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN severity VARCHAR(16) NOT NULL DEFAULT 'info'")
        if "category" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN category VARCHAR(32) NOT NULL DEFAULT 'system'")
        if "source" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN source VARCHAR(100) NULL")
        if "is_read" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN is_read BOOLEAN DEFAULT FALSE")
        if "is_resolved" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN is_resolved BOOLEAN DEFAULT FALSE")
        if "created_at" not in columns:
            cur.execute("ALTER TABLE alerts ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

        cur.execute("SHOW COLUMNS FROM alerts")
        columns = {str(row["Field"]).lower() for row in (cur.fetchall() or [])}

        if "message" in columns:
            cur.execute("UPDATE alerts SET description = COALESCE(description, message) WHERE description IS NULL OR description = ''")
        if "type" in columns:
            cur.execute(
                """
                UPDATE alerts
                SET category = COALESCE(
                    category,
                    CASE type
                        WHEN 'carbon' THEN 'emission'
                        WHEN 'goal' THEN 'system'
                        WHEN 'aqi' THEN 'aqi'
                        WHEN 'electricity' THEN 'electricity'
                        WHEN 'transport' THEN 'transport'
                        WHEN 'food' THEN 'food'
                        ELSE 'system'
                    END
                )
                WHERE category IS NULL OR category = ''
                """
            )

        cur.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1")
        first_user = cur.fetchone()
        default_user_id = first_user["id"] if isinstance(first_user, dict) else (first_user[0] if first_user else None)

        if default_user_id is not None:
            cur.execute("UPDATE alerts SET user_id = %s WHERE user_id IS NULL", (default_user_id,))
        cur.execute("DELETE FROM alerts WHERE user_id IS NULL")

        cur.execute("UPDATE alerts SET title = 'Alert' WHERE title IS NULL OR title = ''")
        cur.execute("UPDATE alerts SET description = 'No details available.' WHERE description IS NULL OR description = ''")
        cur.execute("UPDATE alerts SET severity = 'info' WHERE severity NOT IN ('high','medium','low','info') OR severity IS NULL")
        cur.execute("UPDATE alerts SET category = 'system' WHERE category NOT IN ('transport','electricity','food','aqi','compliance','system','emission') OR category IS NULL")

        cur.execute("ALTER TABLE alerts MODIFY user_id INT NOT NULL")
        cur.execute("ALTER TABLE alerts MODIFY title VARCHAR(255) NOT NULL")
        cur.execute("ALTER TABLE alerts MODIFY description TEXT NOT NULL")
        cur.execute("ALTER TABLE alerts MODIFY severity ENUM('high', 'medium', 'low', 'info') NOT NULL")
        cur.execute("ALTER TABLE alerts MODIFY category ENUM('transport', 'electricity', 'food', 'aqi', 'compliance', 'system', 'emission') NOT NULL")
        cur.execute("ALTER TABLE alerts MODIFY source VARCHAR(100) NULL")
        cur.execute("ALTER TABLE alerts MODIFY is_read BOOLEAN DEFAULT FALSE")
        cur.execute("ALTER TABLE alerts MODIFY is_resolved BOOLEAN DEFAULT FALSE")
        cur.execute("ALTER TABLE alerts MODIFY created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

        cur.execute("SHOW INDEX FROM alerts WHERE Key_name = 'idx_alerts_user_created'")
        if cur.fetchone() is None:
            cur.execute("CREATE INDEX idx_alerts_user_created ON alerts (user_id, created_at)")

        cur.execute(
            """
            SELECT CONSTRAINT_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'alerts'
              AND COLUMN_NAME = 'user_id'
              AND REFERENCED_TABLE_NAME = 'users'
            LIMIT 1
            """
        )
        fk_row = cur.fetchone()
        if fk_row is None:
            cur.execute("ALTER TABLE alerts ADD CONSTRAINT fk_alerts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE")

        mysql.connection.commit()
        _ALERTS_READY = True
    except Exception:
        mysql.connection.rollback()
    finally:
        cur.close()


def _insert_alert_if_needed(
    cur,
    *,
    user_id: int,
    title: str,
    description: str,
    severity: str,
    category: str,
    source: str,
) -> bool:
    cur.execute(
        """
        SELECT id
        FROM alerts
        WHERE user_id = %s
          AND title = %s
          AND severity = %s
          AND category = %s
          AND is_resolved = FALSE
          AND created_at >= (NOW() - INTERVAL 24 HOUR)
        LIMIT 1
        """,
        (user_id, title, severity, category),
    )
    if cur.fetchone():
        return False

    cur.execute(
        """
        INSERT INTO alerts (user_id, title, description, severity, category, source)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (user_id, title, description, severity, category, source),
    )
    return True


def _days_remaining_in_month(today: date) -> int:
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    last_day = next_month - timedelta(days=1)
    return last_day.day - today.day


def _get_monthly_budget(cur, user_id: int) -> float:
    cur.execute("SHOW COLUMNS FROM users LIKE 'monthly_goal_kg'")
    if cur.fetchone():
        return max(
            0.0,
            _scalar(
                cur,
                "SELECT COALESCE(monthly_goal_kg, 270) FROM users WHERE id=%s",
                (user_id,),
            ),
        )
    return 270.0


def _get_electricity_target(cur, user_id: int, monthly_budget: float) -> float:
    cur.execute("SHOW COLUMNS FROM users LIKE 'electricity_monthly_target_kg'")
    if cur.fetchone():
        target = _scalar(
            cur,
            "SELECT COALESCE(electricity_monthly_target_kg, 0) FROM users WHERE id=%s",
            (user_id,),
        )
        if target > 0:
            return target
    return max(50.0, monthly_budget * 0.35)


def _check_compliance(cur, user_id: int, today: date) -> bool:
    cur.execute("SHOW TABLES LIKE 'compliance_reports'")
    if not cur.fetchone():
        return False

    cur.execute("SHOW COLUMNS FROM compliance_reports")
    col_names = {row["Field"] for row in (cur.fetchall() or [])}
    if "due_date" not in col_names:
        return False

    verification_condition = None
    if "is_verified" in col_names:
        verification_condition = "(is_verified = 0 OR is_verified IS NULL)"
    elif "verified" in col_names:
        verification_condition = "(verified = 0 OR verified IS NULL)"
    elif "is_data_verified" in col_names:
        verification_condition = "(is_data_verified = 0 OR is_data_verified IS NULL)"
    elif "verification_status" in col_names:
        verification_condition = "(LOWER(verification_status) <> 'verified' OR verification_status IS NULL)"

    if not verification_condition:
        return False

    user_filter = ""
    params: list[Any] = [today, today + timedelta(days=5)]
    if "user_id" in col_names:
        user_filter = "AND user_id = %s"
        params.append(user_id)

    cur.execute(
        f"""
        SELECT COUNT(*) AS total_due
        FROM compliance_reports
        WHERE due_date BETWEEN %s AND %s
          AND {verification_condition}
          {user_filter}
        """,
        tuple(params),
    )
    row = cur.fetchone() or {}
    due_count = row.get("total_due", 0) if isinstance(row, dict) else (row[0] if row else 0)
    return int(due_count or 0) > 0


def _to_number(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        digits = "".join(ch for ch in value if ch.isdigit() or ch in ".-")
        if digits:
            try:
                return float(digits)
            except ValueError:
                return 0.0
    return 0.0


def check_and_generate_alerts(user_id: int, aqi_data: dict | None = None) -> None:
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    today = date.today()
    days_remaining = _days_remaining_in_month(today)

    try:
        # Transport alerts
        cur.execute(
            """
            SELECT COALESCE(co2_kg, 0) AS latest_trip
            FROM transport_logs
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        latest_row = cur.fetchone() or {}
        latest_trip = float((latest_row.get("latest_trip") if isinstance(latest_row, dict) else latest_row[0]) or 0)

        transport_30d = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND DATE(created_at) >= (CURDATE() - INTERVAL 30 DAY)
            """,
            (user_id,),
        )
        transport_avg_daily_30 = transport_30d / 30.0
        transport_week_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND DATE(created_at) >= (CURDATE() - INTERVAL 7 DAY)
            """,
            (user_id,),
        )
        transport_avg_weekly = transport_avg_daily_30 * 7.0
        transport_today = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND DATE(created_at) = CURDATE()
            """,
            (user_id,),
        )

        if transport_today > 0:
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Transport activity logged today",
                description=f"You logged {transport_today:.2f} kg CO2 from transport today. Keep an eye on your daily footprint.",
                severity="info",
                category="transport",
                source="Transport logger",
            )

        if transport_avg_daily_30 > 0 and latest_trip > (2 * transport_avg_daily_30):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Transport spike detected",
                description=(
                    f"Latest trip emitted {latest_trip:.2f} kg CO2, above 2x your 30-day daily transport average "
                    f"({transport_avg_daily_30:.2f} kg)."
                ),
                severity="high",
                category="transport",
                source="Transport logger",
            )

        if transport_avg_weekly > 0 and transport_week_total > (1.5 * transport_avg_weekly):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="High weekly transport emissions",
                description=(
                    f"Your last 7 days transport emissions reached {transport_week_total:.2f} kg CO2, over 150% of your "
                    f"personal weekly average ({transport_avg_weekly:.2f} kg)."
                ),
                severity="medium",
                category="transport",
                source="Transport logger",
            )

        # Electricity alerts
        electricity_today = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM electricity_logs
            WHERE user_id = %s AND DATE(logged_at) = CURDATE()
            """,
            (user_id,),
        )
        electricity_30d = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM electricity_logs
            WHERE user_id = %s AND DATE(logged_at) >= (CURDATE() - INTERVAL 30 DAY)
            """,
            (user_id,),
        )
        electricity_avg_daily_30 = electricity_30d / 30.0

        if electricity_today > 0:
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Electricity activity logged today",
                description=f"You logged {electricity_today:.2f} kg CO2 from electricity today. Check which appliance is driving usage.",
                severity="info",
                category="electricity",
                source="Electricity logger",
            )

        if electricity_avg_daily_30 > 0 and electricity_today > (2 * electricity_avg_daily_30):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Electricity usage spike detected",
                description=(
                    f"Today's electricity emissions are {electricity_today:.2f} kg CO2, above 2x your 30-day daily average "
                    f"({electricity_avg_daily_30:.2f} kg)."
                ),
                severity="high",
                category="electricity",
                source="Electricity logger",
            )

        monthly_budget = _get_monthly_budget(cur, user_id)
        electricity_target = _get_electricity_target(cur, user_id, monthly_budget)
        food_today_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(total_co2), 0)
            FROM meal_logs
            WHERE user_id = %s AND log_date = CURDATE()
            """,
            (user_id,),
        )

        if food_today_total > 0:
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Food activity logged today",
                description=f"You logged {food_today_total:.2f} kg CO2 from meals today. Consider lower-emission options where possible.",
                severity="info",
                category="food",
                source="Food logger",
            )

        electricity_month_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM electricity_logs
            WHERE user_id = %s
              AND MONTH(logged_at) = MONTH(CURDATE())
              AND YEAR(logged_at) = YEAR(CURDATE())
            """,
            (user_id,),
        )
        if days_remaining >= 10 and electricity_month_total > (0.8 * electricity_target):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Electricity nearing monthly target",
                description=(
                    f"You have used {electricity_month_total:.2f} kg CO2 from electricity this month, above 80% of your "
                    f"target ({electricity_target:.2f} kg) with {days_remaining} days remaining."
                ),
                severity="medium",
                category="electricity",
                source="Electricity logger",
            )

        # Food alerts
        cur.execute(
            """
            SELECT COUNT(*) AS high_meal_count
            FROM meal_logs
            WHERE user_id = %s AND log_date = CURDATE() AND total_co2 > 2
            """,
            (user_id,),
        )
        meal_row = cur.fetchone() or {}
        high_meal_count = int((meal_row.get("high_meal_count") if isinstance(meal_row, dict) else meal_row[0]) or 0)

        if high_meal_count >= 3:
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="High-emission meal pattern today",
                description=(
                    f"You logged {high_meal_count} meals above 2 kg CO2 today. Consider lower-emission food alternatives."
                ),
                severity="medium",
                category="food",
                source="Food logger",
            )

        food_week_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM user_activity
            WHERE user_id = %s
              AND LOWER(category) = 'food'
              AND COALESCE(activity_date, DATE(created_at)) >= (CURDATE() - INTERVAL 7 DAY)
            """,
            (user_id,),
        )
        food_30d_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM user_activity
            WHERE user_id = %s
              AND LOWER(category) = 'food'
              AND COALESCE(activity_date, DATE(created_at)) >= (CURDATE() - INTERVAL 30 DAY)
            """,
            (user_id,),
        )
        food_avg_weekly = (food_30d_total / 30.0) * 7.0

        if food_avg_weekly > 0 and food_week_total > (1.3 * food_avg_weekly):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Weekly food emissions trending up",
                description=(
                    f"Food emissions in the last 7 days are {food_week_total:.2f} kg CO2, over 30% above your "
                    f"personal weekly average ({food_avg_weekly:.2f} kg)."
                ),
                severity="low",
                category="food",
                source="Food logger",
            )

        # Monthly budget alerts
        transport_month_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s
              AND MONTH(created_at) = MONTH(CURDATE())
              AND YEAR(created_at) = YEAR(CURDATE())
            """,
            (user_id,),
        )
        food_month_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM user_activity
            WHERE user_id = %s
              AND LOWER(category) = 'food'
              AND MONTH(COALESCE(activity_date, DATE(created_at))) = MONTH(CURDATE())
              AND YEAR(COALESCE(activity_date, DATE(created_at))) = YEAR(CURDATE())
            """,
            (user_id,),
        )
        other_month_total = _scalar(
            cur,
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM user_activity
            WHERE user_id = %s
              AND LOWER(category) NOT IN ('food', 'transport', 'electricity')
              AND MONTH(COALESCE(activity_date, DATE(created_at))) = MONTH(CURDATE())
              AND YEAR(COALESCE(activity_date, DATE(created_at))) = YEAR(CURDATE())
            """,
            (user_id,),
        )

        month_used = transport_month_total + electricity_month_total + food_month_total + other_month_total
        if month_used > monthly_budget:
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Monthly CO2 budget exceeded",
                description=(
                    f"You have emitted {month_used:.2f} kg CO2 this month, exceeding your budget of {monthly_budget:.2f} kg."
                ),
                severity="high",
                category="emission",
                source="Budget monitor",
            )
        elif days_remaining >= 10 and month_used > (0.75 * monthly_budget):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Monthly CO2 budget warning",
                description=(
                    f"You have used {month_used:.2f} kg CO2 ({(month_used / monthly_budget) * 100:.1f}%) with "
                    f"{days_remaining} days left this month."
                ),
                severity="medium",
                category="emission",
                source="Budget monitor",
            )

        # AQI alerts (trigger on AQI page refresh)
        if aqi_data is not None:
            pm25 = _to_number(aqi_data.get("pm25"))
            if pm25 > 150:
                _insert_alert_if_needed(
                    cur,
                    user_id=user_id,
                    title="Hazardous PM2.5 level",
                    description=f"Current PM2.5 is {pm25:.1f}. Avoid outdoor activity and use protective masks.",
                    severity="high",
                    category="aqi",
                    source="AQI live monitor",
                )
            elif pm25 >= 100:
                _insert_alert_if_needed(
                    cur,
                    user_id=user_id,
                    title="Elevated PM2.5 level",
                    description=f"Current PM2.5 is {pm25:.1f}. Limit prolonged outdoor exposure.",
                    severity="medium",
                    category="aqi",
                    source="AQI live monitor",
                )
            elif pm25 < 50:
                cur.execute(
                    """
                    SELECT id
                    FROM alerts
                    WHERE user_id = %s
                      AND category = 'aqi'
                      AND severity IN ('high', 'medium')
                      AND created_at >= (NOW() - INTERVAL 72 HOUR)
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (user_id,),
                )
                if cur.fetchone():
                    _insert_alert_if_needed(
                        cur,
                        user_id=user_id,
                        title="Air quality improving",
                        description=f"PM2.5 has dropped to {pm25:.1f}. Conditions are now safer than recent elevated levels.",
                        severity="info",
                        category="aqi",
                        source="AQI live monitor",
                    )

        # Compliance alert
        if _check_compliance(cur, user_id, today):
            _insert_alert_if_needed(
                cur,
                user_id=user_id,
                title="Compliance deadline approaching",
                description="An emission report is due within 5 days and one or more sources remain unverified.",
                severity="low",
                category="compliance",
                source="Compliance monitor",
            )

        mysql.connection.commit()
    except Exception:
        mysql.connection.rollback()
    finally:
        cur.close()


def get_alerts_for_user(user_id: int) -> list[dict[str, Any]]:
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute(
            """
            SELECT id, user_id, title, description, severity, category, source, is_read, is_resolved, created_at
            FROM alerts
            WHERE user_id = %s
            ORDER BY is_read ASC, created_at DESC
            """,
            (user_id,),
        )
        return [dict(row) for row in (cur.fetchall() or [])]
    finally:
        cur.close()


def get_alert_counts(user_id: int) -> dict[str, int]:
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN is_read = FALSE THEN 1 ELSE 0 END) AS unread,
                SUM(CASE WHEN severity = 'high' AND is_read = FALSE THEN 1 ELSE 0 END) AS high_severity,
                SUM(CASE WHEN is_resolved = TRUE THEN 1 ELSE 0 END) AS resolved
            FROM alerts
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cur.fetchone() or {}
    finally:
        cur.close()

    return {
        "total": int(row.get("total", 0) or 0),
        "unread": int(row.get("unread", 0) or 0),
        "high_severity": int(row.get("high_severity", 0) or 0),
        "resolved": int(row.get("resolved", 0) or 0),
    }


def alerts_page(user_id: int) -> str:
    check_and_generate_alerts(user_id)
    alerts = get_alerts_for_user(user_id)
    counts = get_alert_counts(user_id)
    return render_template(
        "alerts.html",
        alerts=alerts,
        total=counts["total"],
        unread=counts["unread"],
        high=counts["high_severity"],
        resolved=counts["resolved"],
    )


def mark_alert_read(user_id: int, alert_id: int):
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute("UPDATE alerts SET is_read=TRUE WHERE id=%s AND user_id=%s", (alert_id, user_id))
        mysql.connection.commit()
    finally:
        cur.close()
    return jsonify({"success": True})


def resolve_alert(user_id: int, alert_id: int):
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute(
            "UPDATE alerts SET is_resolved=TRUE, is_read=TRUE WHERE id=%s AND user_id=%s",
            (alert_id, user_id),
        )
        mysql.connection.commit()
    finally:
        cur.close()
    return jsonify({"success": True})


def mark_all_read(user_id: int):
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute("UPDATE alerts SET is_read=TRUE WHERE is_read=FALSE AND user_id=%s", (user_id,))
        mysql.connection.commit()
    finally:
        cur.close()
    return jsonify({"success": True})


def dismiss_alert(user_id: int, alert_id: int):
    _ensure_alerts_table()
    cur = mysql.connection.cursor()
    try:
        cur.execute("DELETE FROM alerts WHERE id=%s AND user_id=%s", (alert_id, user_id))
        mysql.connection.commit()
    finally:
        cur.close()
    return jsonify({"success": True})


def alerts_count_json(user_id: int):
    counts = get_alert_counts(user_id)
    return jsonify({"unread": counts["unread"], "high_severity": counts["high_severity"]})


def unread_alerts_count(user_id: int) -> int:
    return get_alert_counts(user_id).get("unread", 0)
