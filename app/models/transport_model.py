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
                origin,
                destination,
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


def get_transport_stats(user_id):
    return {
        "today_co2": round(get_today_co2(user_id), 3),
        "total_trips": int(get_total_trips(user_id)),
        "month_co2": round(get_month_co2(user_id), 3),
        "co2_saved": round(get_co2_saved(user_id), 3),
    }


def get_transport_history(user_id, limit=10):
    logs = get_recent_logs(user_id, limit=limit)
    output = []
    for row in logs:
        output.append(
            {
                "id": row.get("id"),
                "mode": row.get("mode"),
                "origin": row.get("origin") or "Origin",
                "destination": row.get("destination") or "Destination",
                "distance_km": float(row.get("distance_km") or 0),
                "co2_kg": float(row.get("co2_kg") or 0),
                "trip_date": row.get("trip_date").isoformat() if row.get("trip_date") else None,
                "created_at": row.get("created_at"),
            }
        )
    return output


def get_active_transport_modes():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, name, icon_class, fuel_type, co2_per_km, is_active
            FROM transport_modes
            WHERE is_active = 1
            ORDER BY id ASC
            """
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()
        conn.close()


def insert_transport_log(user_id, transport_mode, origin, destination, distance_km, co2_kg):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO transport_logs
            (user_id, mode, origin, destination,
             distance_km, co2_kg, trip_date)
            VALUES (%s, %s, %s, %s, %s, %s, CURDATE())
        """,
            (
                user_id,
                transport_mode,
                origin,
                destination,
                float(distance_km),
                float(co2_kg),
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
