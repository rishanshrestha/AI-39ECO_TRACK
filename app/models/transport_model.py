from app.utils.extensions import get_db_connection


def _ensure_transport_table(cursor, conn) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS transport_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            transport_mode VARCHAR(50) NOT NULL,
            origin_name VARCHAR(255),
            destination_name VARCHAR(255),
            distance_km DECIMAL(10,2),
            co2_kg DECIMAL(10,4),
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

    if "origin_name" not in columns:
        cursor.execute("ALTER TABLE transport_logs ADD COLUMN origin_name VARCHAR(255) NULL")
    if "destination_name" not in columns:
        cursor.execute("ALTER TABLE transport_logs ADD COLUMN destination_name VARCHAR(255) NULL")
    if "created_at" not in columns and "logged_at" in columns:
        cursor.execute("ALTER TABLE transport_logs CHANGE COLUMN logged_at created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    if "notes" in columns:
        cursor.execute("UPDATE transport_logs SET origin_name = notes WHERE origin_name IS NULL AND notes IS NOT NULL")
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
                transport_mode,
                origin_name,
                destination_name,
                distance_km,
                co2_kg,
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
        _ensure_transport_table(cursor, conn)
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
        _ensure_transport_table(cursor, conn)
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
        "co2_saved": round(get_co2_saved(user_id), 3),
    }


def get_transport_history(user_id, limit=10):
    logs = get_recent_logs(user_id, limit=limit)
    output = []
    for row in logs:
        output.append(
            {
                "id": row.get("id"),
                "transport_mode": row.get("transport_mode"),
                "origin_name": row.get("origin_name") or "Origin",
                "destination_name": row.get("destination_name") or "Destination",
                "distance_km": float(row.get("distance_km") or 0),
                "co2_kg": float(row.get("co2_kg") or 0),
                "created_at": row.get("logged_at"),
            }
        )
    return output


def insert_transport_log(user_id, transport_mode, origin_name, destination_name, distance_km, co2_kg):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _ensure_transport_table(cursor, conn)
        cursor.execute(
            """
            INSERT INTO transport_logs
                (user_id, transport_mode, origin_name, destination_name, distance_km, co2_kg)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                transport_mode,
                origin_name,
                destination_name,
                float(distance_km),
                float(co2_kg),
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conn.close()
