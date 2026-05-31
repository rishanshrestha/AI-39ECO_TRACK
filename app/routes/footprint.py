from flask import Blueprint
from flask import render_template, request, jsonify, session
from app.utils.db import get_db_connection
from app.models.carbon_footprint import TransportFootprint
from app.controllers.footprint_controller import calculate_footprint
from app.services.footprint_service import calculate_transport_footprint
from app import mysql

footprint_bp = Blueprint(
    "footprint",
    __name__
)

# Footprint home route

@footprint_bp.route("/", methods=["GET", "POST"])
def footprint_home():
    return calculate_footprint()


# Transport footprint route

@footprint_bp.route("/transport", methods=["GET", "POST"])
def transport():

    result = None

    if request.method == "POST":
        distance = float(request.form.get("transport", 0))
        result = calculate_transport_footprint(distance)

    return render_template(
        "footprint/transport.html",
        result=result
    )
    
    
# =========================================================
# 1. SAVE TRANSPORT RECORD (POST)
# =========================================================
@footprint_bp.route("/api/transport", methods=["POST"])
def save_transport():
    try:
        data = request.get_json() or {}

        from_location = data.get("from_location")
        to_location = data.get("to_location")
        transport_mode = data.get("transport_mode")

        distance_km = float(data.get("distance_km", 0))
        passengers = int(data.get("passengers", 1))

        # Calculate CO2 automatically (recommended)
        co2_kg = calculate_transport_footprint(distance_km, transport_mode, passengers)

        cursor = mysql.connection.cursor()

        cursor.execute("""
            INSERT INTO transport_footprints 
            (from_location, to_location, transport_mode, distance_km, passengers, co2_kg)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (from_location, to_location, transport_mode, distance_km, passengers, co2_kg))

        mysql.connection.commit()
        cursor.close()

        return jsonify({
            "success": True,
            "message": "Transport record saved",
            "co2_kg": co2_kg
        })

    except ValueError:
        return jsonify({"success": False, "error": "Invalid numeric input"}), 400

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# =========================================================
# 2. GET TRANSPORT HISTORY
# =========================================================
@footprint_bp.route("/api/transport/history", methods=["GET"])
def transport_history():
    try:
        cursor = mysql.connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM transport_footprints ORDER BY id DESC")
        rows = cursor.fetchall()
        cursor.close()

        return jsonify({
            "success": True,
            "records": rows
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# =========================================================
# 3. CALCULATE CO2 ONLY (NO DB SAVE)
# =========================================================
@footprint_bp.route("/api/transport/calculate", methods=["POST"])
def calculate_transport():
    try:
        data = request.get_json() or {}

        distance_km = float(data.get("distance_km", 0))
        transport_mode = data.get("transport_mode", "car")
        passengers = int(data.get("passengers", 1))

        if distance_km < 0:
            return jsonify({"success": False, "error": "Distance cannot be negative"}), 400

        co2_kg = calculate_transport_footprint(distance_km, transport_mode, passengers)

        return jsonify({
            "success": True,
            "distance_km": distance_km,
            "transport_mode": transport_mode,
            "passengers": passengers,
            "co2_kg": co2_kg
        })

    except ValueError:
        return jsonify({"success": False, "error": "Invalid input"}), 400

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500