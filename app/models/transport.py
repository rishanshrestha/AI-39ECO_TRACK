import mysql.connector

from app.config import Config


def get_db():
    return mysql.connector.connect(
        host=Config.MYSQL_HOST,
        user=Config.MYSQL_USER,
        password=Config.MYSQL_PASSWORD,
        database=Config.MYSQL_DB,
    )


def get_recent_trips(user_id: int, limit: int = 10) -> list:
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
                 SELECT id,
                     transport_mode AS mode,
                     distance_km,
                     co2_kg,
                     notes AS note,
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


def insert_trip(
    user_id: int,
    mode: str,
    distance_km: float,
    co2_kg: float,
    note: str,
) -> int:
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO transport_logs (user_id, transport_mode, distance_km, co2_kg, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, mode, distance_km, co2_kg, note),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conn.close()


def get_trip_by_id(trip_id: int, user_id: int) -> dict:
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
                 SELECT id,
                     transport_mode AS mode,
                     distance_km,
                     co2_kg,
                     notes AS note,
                     created_at AS logged_at
                 FROM transport_logs
                 WHERE id = %s AND user_id = %s
            """,
            (trip_id, user_id),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def get_monthly_co2_total(user_id: int) -> float:
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT SUM(co2_kg) AS total_kg
            FROM transport_logs
                        WHERE user_id = %s
                            AND MONTH(created_at) = MONTH(NOW())
                            AND YEAR(created_at) = YEAR(NOW())
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {}
        return float(row.get("total_kg") or 0.0)
    finally:
        cursor.close()
        conn.close()
