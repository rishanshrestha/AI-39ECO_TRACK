from app.extensions import mysql

EMISSION_FACTORS = {
    "diesel": 2.68,
    "petrol": 2.31,
    "lpg": 1.51,
    "natural gas": 2.75,
    "coal": 2.42,
}


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def ensure_industry_schema() -> None:
    conn = mysql.connection
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS industry_fuel_consumption (
                id INT AUTO_INCREMENT PRIMARY KEY,
                fuel_type VARCHAR(50) NOT NULL,
                quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
                unit VARCHAR(20) NOT NULL DEFAULT 'L',
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS industry_emissions_intensity (
                id INT AUTO_INCREMENT PRIMARY KEY,
                fuel_id INT NOT NULL,
                fuel_type VARCHAR(50) NOT NULL,
                quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
                emission_factor DECIMAL(10,4) NOT NULL DEFAULT 0,
                emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_industry_emissions_fuel (fuel_id),
                INDEX idx_industry_emissions_type (fuel_type)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS industry_risk (
                id INT AUTO_INCREMENT PRIMARY KEY,
                total_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                total_diesel_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                total_petrol_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                total_coal_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                total_natural_gas_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                total_lpg_emissions DECIMAL(10,4) NOT NULL DEFAULT 0,
                risk_level VARCHAR(16) NOT NULL DEFAULT 'LOW',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        print("[EcoTrack] Industry schema ensured")
    finally:
        cursor.close()


def _fetch_emission_rows(cursor):
    if _table_exists(cursor, "industry_emissions_intensity"):
        cursor.execute(
            """
            SELECT
                id,
                fuel_id,
                fuel_type,
                quantity,
                emission_factor,
                emissions,
                created_at
            FROM industry_emissions_intensity
            ORDER BY id DESC
            """
        )
        return cursor.fetchall() or []

    if _table_exists(cursor, "industry_fuel_consumption"):
        cursor.execute(
            """
            SELECT
                id,
                id AS fuel_id,
                fuel_type,
                quantity,
                NULL AS emission_factor,
                0 AS emissions,
                created_at
            FROM industry_fuel_consumption
            ORDER BY id DESC
            """
        )
        return cursor.fetchall() or []

    return []


def save_fuel_record(data):
    ensure_industry_schema()
    conn = mysql.connection
    cursor = conn.cursor()

    try:
        fuel_type = str(data.get("fuel_type", "")).lower().strip()
        quantity = float(data.get("quantity", 0) or 0)
        unit = data.get("unit") or "L"
        notes = data.get("notes")

        cursor.execute(
            """
            INSERT INTO industry_fuel_consumption
            (fuel_type, quantity, unit, notes)
            VALUES (%s, %s, %s, %s)
            """,
            (fuel_type, quantity, unit, notes),
        )
        conn.commit()

        fuel_id = cursor.lastrowid
        emission_factor = float(EMISSION_FACTORS.get(fuel_type, 0) or 0)
        emissions = float(quantity) * emission_factor

        cursor.execute(
            """
            INSERT INTO industry_emissions_intensity
            (fuel_id, fuel_type, quantity, emission_factor, emissions)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                fuel_type = VALUES(fuel_type),
                quantity = VALUES(quantity),
                emission_factor = VALUES(emission_factor),
                emissions = VALUES(emissions)
            """,
            (fuel_id, fuel_type, quantity, emission_factor, emissions),
        )
        conn.commit()

        return fuel_id
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()


def get_emissions_data():
    try:
        ensure_industry_schema()
        cursor = mysql.connection.cursor()
        try:
            rows = _fetch_emission_rows(cursor)
            return rows
        finally:
            cursor.close()
    except Exception as e:
        print("DATABASE ERROR:", e)
        return []


def get_emission_records():
    ensure_industry_schema()
    cursor = mysql.connection.cursor()
    try:
        return _fetch_emission_rows(cursor)
    finally:
        cursor.close()


def save_risk(
    total_emissions,
    total_diesel_emissions,
    total_petrol_emissions,
    total_coal_emissions,
    total_natural_gas_emissions,
    total_lpg_emissions,
    risk_level,
):
    """Save a risk record. Expects all totals and the risk_level."""
    ensure_industry_schema()
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO industry_risk
            (
                total_emissions,
                total_diesel_emissions,
                total_petrol_emissions,
                total_coal_emissions,
                total_natural_gas_emissions,
                total_lpg_emissions,
                risk_level,
                created_at
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP)
            """,
            (
                total_emissions,
                total_diesel_emissions,
                total_petrol_emissions,
                total_coal_emissions,
                total_natural_gas_emissions,
                total_lpg_emissions,
                risk_level,
            ),
        )
        mysql.connection.commit()
    finally:
        cursor.close()


def get_compliance_data():
    ensure_industry_schema()
    cursor = mysql.connection.cursor()
    try:
        records = _fetch_emission_rows(cursor)
        low_risk = sum(1 for r in records if float(r.get("emissions", 0) or 0) < 5)
        medium_risk = sum(1 for r in records if 5 <= float(r.get("emissions", 0) or 0) <= 15)
        high_risk = sum(1 for r in records if float(r.get("emissions", 0) or 0) > 15)

        print("MODEL DATA:", records)  # debug
        print("Compliance risk counts:", low_risk, medium_risk, high_risk)
        return records
    finally:
        cursor.close()
