from datetime import date

from app.utils.extensions import get_db_connection


def _ensure_transport_table(cursor, conn) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS transport_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            mode VARCHAR(30) NOT NULL,
            origin VARCHAR(255) NOT NULL,
            destination VARCHAR(255) NOT NULL,
            distance_km DECIMAL(10,2) NOT NULL,
            co2_kg DECIMAL(10,4) NOT NULL,
            trip_date DATE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_transport_logs_user_created (user_id, created_at),
            CONSTRAINT fk_transport_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    cursor.execute("SHOW COLUMNS FROM transport_logs")
    raw_columns = cursor.fetchall() or []
    columns = set()
    for row in raw_columns:
        if isinstance(row, dict):
            columns.add(str(row.get("Field", "")).lower())
        else:
            columns.add(str(row[0]).lower())

    if "mode" not in columns and "transport_mode" in columns:
        cursor.execute("ALTER TABLE transport_logs CHANGE COLUMN transport_mode mode VARCHAR(30) NOT NULL")
    if "origin" not in columns and "origin_name" in columns:
        cursor.execute("ALTER TABLE transport_logs CHANGE COLUMN origin_name origin VARCHAR(255) NOT NULL")
    if "destination" not in columns and "destination_name" in columns:
        cursor.execute("ALTER TABLE transport_logs CHANGE COLUMN destination_name destination VARCHAR(255) NOT NULL")
    if "trip_date" not in columns:
        cursor.execute("ALTER TABLE transport_logs ADD COLUMN trip_date DATE NOT NULL DEFAULT (CURRENT_DATE)")
    if "created_at" not in columns:
        cursor.execute("ALTER TABLE transport_logs ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    conn.commit()


def get_recent_logs(user_id, limit=20):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_transport_table(cursor, conn)
        cursor.execute(
            """
            SELECT
                id,
                user_id,
                mode,
                distance_km,
                co2_kg,
                trip_date,
                created_at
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
        _ensure_transport_table(cursor, conn)
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND trip_date = CURDATE()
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
        _ensure_transport_table(cursor, conn)
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s
              AND MONTH(trip_date) = MONTH(NOW())
              AND YEAR(trip_date) = YEAR(NOW())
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
        _ensure_transport_table(cursor, conn)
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
        _ensure_transport_table(cursor, conn)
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
        return cursor.lastrowid, float(co2_kg)

    except Exception as e:
        conn.rollback()
        raise e

    finally:
        cursor.close()
        conn.close()
