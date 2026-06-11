from datetime import date

from app.utils.extensions import get_db_connection


def get_recent_logs(user_id, limit=20):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                id,
                user_id,
                mode,
                distance_km,
                co2_kg,
                notes AS route_label,
                created_at AS logged_at
            FROM transport_logs
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (user_id, limit),
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()
        conn.close()


def get_today_co2(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND DATE(created_at) = CURDATE()
            """,
            (user_id,),
        )
        result = cursor.fetchone()[0]
        return float(result or 0)
    finally:
        cursor.close()
        conn.close()


def get_month_co2(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s
              AND MONTH(created_at) = MONTH(NOW())
              AND YEAR(created_at) = YEAR(NOW())
            """,
            (user_id,),
        )
        result = cursor.fetchone()[0]
        return float(result or 0)
    finally:
        cursor.close()
        conn.close()


def get_total_trips(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT COUNT(*) FROM transport_logs WHERE user_id = %s",
            (user_id,),
        )
        result = cursor.fetchone()[0]
        return int(result or 0)
    finally:
        cursor.close()
        conn.close()


def get_co2_saved(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT COALESCE(
                SUM(GREATEST(0, 0.171 * distance_km - co2_kg)), 0
            )
            FROM transport_logs
            WHERE user_id = %s
            """,
            (user_id,),
        )
        result = cursor.fetchone()[0]
        return float(result or 0)
    finally:
        cursor.close()
        conn.close()


def insert_transport_log(user_id, transport_mode, distance_km, co2_kg, route_label, origin, destination):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        MODE_NAME_MAP = {
            "e_bike": "E-Bike",
            "flight_international": "Flight intl",
        }
        normalized = MODE_NAME_MAP.get(transport_mode) or transport_mode.replace("_", " ").capitalize()
        cursor.execute(
            """
            SELECT id
            FROM transport_modes
            WHERE name = %s
            """,
            (normalized,),
        )
        mode_row = cursor.fetchone()
        if not mode_row:
            raise ValueError(f"Unknown transport mode: {transport_mode} (normalized: {normalized})")

        mode_id = mode_row[0] if not isinstance(mode_row, dict) else mode_row.get("id")
        cursor.execute(
            """
            INSERT INTO transport_logs
                (user_id, mode, mode_id, distance_km, co2_kg, notes, origin, destination, from_location, to_location, date)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                transport_mode,
                mode_id,
                float(distance_km),
                float(co2_kg),
                route_label,
                origin,
                destination,
                origin,
                destination,
                date.today(),
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conn.close()
