from datetime import date

from app.utils.extensions import get_db_connection


TRANSPORT_MODE_ROWS = [
    ("Car", "fa-car", "petrol", 0.1710, 1),
    ("Bus", "fa-bus", "diesel", 0.0890, 1),
    ("Train", "fa-train", "electric", 0.0410, 1),
    ("Flight", "fa-plane", "jet_fuel", 0.2550, 1),
    ("Motorbike", "fa-motorcycle", "petrol", 0.0890, 1),
    ("Taxi", "fa-taxi", "petrol", 0.1710, 1),
    ("E-Bike", "fa-bicycle", "electric", 0.0220, 1),
    ("Bicycle", "fa-bicycle", "none", 0.0, 1),
    ("Walking", "fa-person-walking", "none", 0.0, 1),
    ("Car Petrol", "fa-car", "petrol", 0.1710, 1),
    ("Car Diesel", "fa-car", "diesel", 0.1580, 1),
    ("Car Electric", "fa-car-bolt", "electric", 0.0420, 1),
    ("Motorbike Petrol", "fa-motorcycle", "petrol", 0.0890, 1),
    ("Motorbike Electric", "fa-motorcycle", "electric", 0.0110, 1),
    ("Microbus", "fa-van-shuttle", "diesel", 0.0280, 1),
    ("Tempo", "fa-taxi", "diesel", 0.0320, 1),
    ("Rickshaw Electric", "fa-bicycle", "electric", 0.0080, 1),
    ("Cycling", "fa-person-biking", "human", 0.0, 1),
    ("Flight Domestic", "fa-plane", "jet_fuel", 0.2550, 1),
    ("Flight International", "fa-plane", "jet_fuel", 0.1950, 1),
    ("Flight intl", "fa-plane", "jet_fuel", 0.1950, 1),
    ("Bike", "fa-bicycle", "human", 0.0, 1),
    ("Walk", "fa-person-walking", "human", 0.0, 1),
    ("Ebike", "fa-bicycle", "electric", 0.0220, 1),
]


MODE_NAME_MAP = {
    "motorbike_petrol": "Motorbike Petrol",
    "motorbike_electric": "Motorbike Electric",
    "motorbike": "Motorbike",
    "car": "Car",
    "car_petrol": "Car Petrol",
    "car_diesel": "Car Diesel",
    "car_electric": "Car Electric",
    "microbus": "Microbus",
    "tempo": "Tempo",
    "rickshaw_electric": "Rickshaw Electric",
    "walking": "Walking",
    "walk": "Walk",
    "cycling": "Cycling",
    "bike": "Bike",
    "bicycle": "Bicycle",
    "flight": "Flight",
    "flight_domestic": "Flight Domestic",
    "flight_international": "Flight International",
    "flight_intl": "Flight International",
    "bus": "Bus",
    "taxi": "Taxi",
    "ebike": "E-Bike",
    "e_bike": "E-Bike",
}


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    columns = set()
    for row in cursor.fetchall() or []:
        if isinstance(row, dict):
            field_name = row.get("Field")
        elif isinstance(row, (tuple, list)) and row:
            field_name = row[0]
        else:
            field_name = None
        if field_name:
            columns.add(str(field_name).lower())
    return columns


def _ensure_column(cursor, table_name: str, column_name: str, definition: str, after: str | None = None) -> None:
    columns = _table_columns(cursor, table_name)
    if column_name in columns:
        return
    if after:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {definition} AFTER {after}")
    else:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {definition}")


def _ensure_transport_modes_table(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS transport_modes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            icon_class VARCHAR(64) NULL,
            fuel_type VARCHAR(32) NULL,
            co2_per_km DECIMAL(8,4) NOT NULL DEFAULT 0,
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_transport_modes_name (name)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def _ensure_transport_logs_table(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS transport_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            mode VARCHAR(30) NOT NULL,
            mode_id INT NULL,
            transport_mode VARCHAR(30) NULL,
            origin VARCHAR(255) NOT NULL,
            origin_name VARCHAR(255) NULL,
            destination VARCHAR(255) NOT NULL,
            destination_name VARCHAR(255) NULL,
            from_location VARCHAR(255) NULL,
            to_location VARCHAR(255) NULL,
            notes VARCHAR(255) NULL,
            route_label VARCHAR(255) NULL,
            distance_km DECIMAL(10,2) NOT NULL,
            co2_kg DECIMAL(10,4) NOT NULL,
            trip_date DATE NOT NULL,
            `date` DATE NULL,
            logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_transport_logs_user_created (user_id, created_at),
            INDEX idx_transport_logs_trip_date (trip_date),
            INDEX idx_transport_logs_logged_at (logged_at),
            CONSTRAINT fk_transport_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_transport_logs_mode FOREIGN KEY (mode_id) REFERENCES transport_modes(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def _seed_transport_modes(cursor) -> None:
    cursor.executemany(
        """
        INSERT IGNORE INTO transport_modes
            (name, icon_class, fuel_type, co2_per_km, is_active)
        VALUES (%s, %s, %s, %s, %s)
        """,
        TRANSPORT_MODE_ROWS,
    )


def ensure_transport_schema() -> None:
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_transport_modes_table(cursor)
        _ensure_transport_logs_table(cursor)

        # Backfill older tables without the newer columns instead of forcing
        # developers to rebuild the database by hand.
        _ensure_column(cursor, "transport_logs", "mode_id", "mode_id INT NULL", after="mode")
        _ensure_column(
            cursor,
            "transport_logs",
            "transport_mode",
            "transport_mode VARCHAR(30) NULL",
            after="mode_id",
        )
        _ensure_column(cursor, "transport_logs", "origin_name", "origin_name VARCHAR(255) NULL", after="origin")
        _ensure_column(
            cursor,
            "transport_logs",
            "destination_name",
            "destination_name VARCHAR(255) NULL",
            after="destination",
        )
        _ensure_column(cursor, "transport_logs", "from_location", "from_location VARCHAR(255) NULL", after="destination_name")
        _ensure_column(cursor, "transport_logs", "to_location", "to_location VARCHAR(255) NULL", after="from_location")
        _ensure_column(cursor, "transport_logs", "notes", "notes VARCHAR(255) NULL", after="to_location")
        _ensure_column(cursor, "transport_logs", "route_label", "route_label VARCHAR(255) NULL", after="notes")
        _ensure_column(cursor, "transport_logs", "trip_date", "trip_date DATE NOT NULL DEFAULT (CURRENT_DATE)", after="co2_kg")
        _ensure_column(cursor, "transport_logs", "date", "`date` DATE NULL", after="trip_date")
        _ensure_column(cursor, "transport_logs", "logged_at", "logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP", after="date")
        _ensure_column(cursor, "transport_logs", "created_at", "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP", after="logged_at")

        _seed_transport_modes(cursor)
        conn.commit()
    finally:
        cursor.close()
        conn.close()


def _normalize_transport_mode_name(transport_mode: str) -> str:
    normalized = (transport_mode or "").strip()
    return MODE_NAME_MAP.get(normalized, normalized.replace("_", " ").title())


def _row_value(row, key: str, default=None):
    if isinstance(row, dict):
        return row.get(key, default)
    return default


def _fetch_mode_id(cursor, normalized_name: str):
    cursor.execute(
        """
        SELECT id
        FROM transport_modes
        WHERE name = %s OR LOWER(name) = LOWER(%s)
        LIMIT 1
        """,
        (normalized_name, normalized_name),
    )
    return cursor.fetchone()


def _ensure_transport_schema_on_connection(cursor, conn) -> None:
    # Reuse the same schema logic on demand so direct model calls are safe even
    # if app startup did not run yet.
    _ensure_transport_modes_table(cursor)
    _ensure_transport_logs_table(cursor)
    _ensure_column(cursor, "transport_logs", "mode_id", "mode_id INT NULL", after="mode")
    _ensure_column(cursor, "transport_logs", "transport_mode", "transport_mode VARCHAR(30) NULL", after="mode_id")
    _ensure_column(cursor, "transport_logs", "origin_name", "origin_name VARCHAR(255) NULL", after="origin")
    _ensure_column(cursor, "transport_logs", "destination_name", "destination_name VARCHAR(255) NULL", after="destination")
    _ensure_column(cursor, "transport_logs", "from_location", "from_location VARCHAR(255) NULL", after="destination_name")
    _ensure_column(cursor, "transport_logs", "to_location", "to_location VARCHAR(255) NULL", after="from_location")
    _ensure_column(cursor, "transport_logs", "notes", "notes VARCHAR(255) NULL", after="to_location")
    _ensure_column(cursor, "transport_logs", "route_label", "route_label VARCHAR(255) NULL", after="notes")
    _ensure_column(cursor, "transport_logs", "trip_date", "trip_date DATE NOT NULL DEFAULT (CURRENT_DATE)", after="co2_kg")
    _ensure_column(cursor, "transport_logs", "date", "`date` DATE NULL", after="trip_date")
    _ensure_column(cursor, "transport_logs", "logged_at", "logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP", after="date")
    _ensure_column(cursor, "transport_logs", "created_at", "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP", after="logged_at")
    _seed_transport_modes(cursor)
    conn.commit()


def get_recent_logs(user_id, limit=20):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_transport_schema_on_connection(cursor, conn)
        cursor.execute(
            """
            SELECT
                id,
                user_id,
                COALESCE(transport_mode, mode) AS transport_mode,
                COALESCE(transport_mode, mode) AS mode,
                COALESCE(route_label, notes, CONCAT(origin, ' -> ', destination)) AS route_label,
                origin,
                destination,
                distance_km,
                co2_kg,
                COALESCE(logged_at, created_at) AS logged_at,
                COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at))) AS trip_date
            FROM transport_logs
            WHERE user_id = %s
            ORDER BY COALESCE(logged_at, created_at) DESC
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
        _ensure_transport_schema_on_connection(cursor, conn)
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s AND COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at))) = CURDATE()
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
        _ensure_transport_schema_on_connection(cursor, conn)
        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0)
            FROM transport_logs
            WHERE user_id = %s
              AND MONTH(COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at)))) = MONTH(NOW())
              AND YEAR(COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at)))) = YEAR(NOW())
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
        _ensure_transport_schema_on_connection(cursor, conn)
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
        _ensure_transport_schema_on_connection(cursor, conn)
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
        _ensure_transport_schema_on_connection(cursor, conn)

        normalized = _normalize_transport_mode_name(transport_mode)
        mode_row = _fetch_mode_id(cursor, normalized)
        if not mode_row:
            raise ValueError(f"Unknown transport mode: {transport_mode} (normalized: {normalized})")

        mode_id = _row_value(mode_row, "id", mode_row[0] if isinstance(mode_row, (tuple, list)) else None)
        trip_date = date.today()
        cursor.execute(
            """
            INSERT INTO transport_logs
                (user_id, mode, mode_id, transport_mode, distance_km, co2_kg, notes, route_label,
                 origin, origin_name, destination, destination_name, from_location, to_location,
                 trip_date, `date`)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                normalized,
                mode_id,
                transport_mode,
                float(distance_km),
                float(co2_kg),
                route_label,
                route_label,
                origin,
                origin,
                destination,
                destination,
                origin,
                destination,
                trip_date,
                trip_date,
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
