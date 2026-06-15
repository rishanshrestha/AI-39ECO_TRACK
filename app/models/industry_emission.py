from app.extensions import mysql

EMISSION_FACTORS = {
    "diesel": 2.68,
    "petrol": 2.31,
    "lpg": 1.51,
    "natural gas": 2.75,
    "coal": 2.42
}



def save_fuel_record(data):
    conn = mysql.connection
    cursor = conn.cursor()

    try:

        fuel_type = data.get("fuel_type", "").lower()
        quantity = float(data.get("quantity", 0))


        cursor.execute("""
            INSERT INTO industry_fuel_consumption
            (fuel_type, quantity, unit, notes)
            VALUES (%s,%s,%s,%s)
        """, (
            fuel_type,
            quantity,
            data["unit"],
            data.get("notes")
        ))

        conn.commit()

        fuel_id = cursor.lastrowid
        
        emission_factor = EMISSION_FACTORS.get(fuel_type, 0)
        emissions = quantity * emission_factor
        
        if emission_factor is None:
            raise ValueError(f"Unknown fuel type: {fuel_type}")

        emissions = float(quantity) * float(emission_factor)
        
        print("Fuel ID:", fuel_id)
        print("quantity =", quantity)
        print("Factor:", emission_factor)
        print("Emissions:", emissions)

        cursor.execute("""
            INSERT INTO industry_emissions_intensity
            (
                fuel_id,
                fuel_type,
                quantity,
                emission_factor,
                emissions
            )
            VALUES (%s,%s,%s,%s,%s)
        """, (
            fuel_id,
            fuel_type,
            quantity,
            emission_factor,
            emissions
        ))

        conn.commit()

        print("Emission inserted successfully")

        return fuel_id

    except Exception as e:
        print("ERROR:", e)
        conn.rollback()
        raise

    finally:
        cursor.close()
        
        
        
def get_emissions_data():
    try:
        conn = mysql.connection
        cursor = conn.cursor()

        cursor.execute("""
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
        """)

        rows = cursor.fetchall()
        cursor.close()

        print("EMISSIONS ROWS:", len(rows))
        return rows

    except Exception as e:
        print("DATABASE ERROR:", e)
        return []
    



def get_emission_records():
    cursor = mysql.connection.cursor()

    cursor.execute("""
        SELECT id,
               fuel_id,
               fuel_type,
               quantity,
               emissions,
                emission_factor,
               created_at
        FROM industry_emissions_intensity
        ORDER BY id DESC
    """)

    rows = cursor.fetchall()
    cursor.close()

    return rows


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
    cursor = mysql.connection.cursor()

    cursor.execute("""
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
    """, (
        total_emissions,
        total_diesel_emissions,
        total_petrol_emissions,
        total_coal_emissions,
        total_natural_gas_emissions,
        total_lpg_emissions,
        risk_level,
    ))

    mysql.connection.commit()
    cursor.close()



def get_compliance_data():
    cursor = mysql.connection.cursor()

    cursor.execute("""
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
    """)

    records = cursor.fetchall()

    low_risk = sum(1 for r in records if float(r['emissions']) < 5)
    medium_risk = sum(
        1 for r in records
        if 5 <= float(r['emissions']) <= 15
    )
    high_risk = sum(
        1 for r in records
        if float(r['emissions']) > 15
    )

    cursor.close()

    print("MODEL DATA:", records)  # debug
    print("Compliance risk counts:", low_risk, medium_risk, high_risk)
    return records