from collections import defaultdict
from datetime import datetime

from flask import render_template, request, jsonify, flash, redirect, url_for

from app.models.industry_emission import save_fuel_record, get_emissions_data
from app.models.industry_emission import (
    get_emission_records,
    save_risk,
    get_compliance_data,
)
from app.extensions import mysql


def _safe_float(value, default=0.0):
    try:
        return float(value if value is not None else default)
    except (TypeError, ValueError):
        return float(default)


def _format_record_date(value):
    if hasattr(value, "strftime"):
        return value.strftime("%b %d")

    text = str(value or "").strip()
    if not text:
        return "Unknown"

    for fmt, length in (
        ("%Y-%m-%d %H:%M:%S", 19),
        ("%Y-%m-%dT%H:%M:%S", 19),
        ("%Y-%m-%d", 10),
    ):
        try:
            return datetime.strptime(text[:length], fmt).strftime("%b %d")
        except ValueError:
            continue

    return text[:12]


def _build_overview_payload(rows):
    normalized_rows = list(rows or [])
    total_fuel = 0.0
    total_emissions = 0.0
    source_totals = defaultdict(float)
    trend_points = []
    active_rows = []

    for row in normalized_rows:
        quantity = _safe_float(row.get("quantity"), 0.0)
        emissions = _safe_float(row.get("emissions"), 0.0)
        fuel_type = str(row.get("fuel_type", "")).strip() or "Unknown"
        created_at = row.get("created_at")

        total_fuel += quantity
        total_emissions += emissions
        source_totals[fuel_type.title()] += emissions

        trend_points.append(
            {
                "label": _format_record_date(created_at),
                "value": round(emissions, 2),
            }
        )

        status = "Completed" if emissions < 50 else "Submitted" if emissions < 150 else "Pending"
        department = "Operations" if fuel_type.lower() in {"diesel", "petrol"} else "Sustainability"

        active_rows.append(
            {
                "date": str(created_at)[:10] if created_at else "Unknown",
                "activity": f"{fuel_type.title()} consumption logged",
                "department": department,
                "status": status,
                "status_class": status.lower(),
            }
        )

    trend_points = list(reversed(trend_points[:6]))

    emission_intensity = round(total_emissions / total_fuel, 2) if total_fuel else 0.0
    compliant_rows = sum(1 for row in normalized_rows if _safe_float(row.get("emissions"), 0.0) <= 15)
    compliance_rate = round((compliant_rows / len(normalized_rows)) * 100, 1) if normalized_rows else 0.0

    if len(trend_points) >= 2:
        previous = trend_points[-2]["value"]
        current = trend_points[-1]["value"]
        delta_pct = ((current - previous) / previous) * 100 if previous else 0.0
    else:
        delta_pct = 0.0

    if delta_pct <= 0:
        trend_badge = {"text": f"Down {abs(delta_pct):.0f}% vs previous", "class": "up-green"}
    else:
        trend_badge = {"text": f"Up {abs(delta_pct):.0f}% vs previous", "class": "up-red"}

    source_labels = list(source_totals.keys())
    source_values = [round(source_totals[label], 2) for label in source_labels]

    return {
        "total_fuel": round(total_fuel, 2),
        "total_emissions": round(total_emissions, 2),
        "emission_intensity": emission_intensity,
        "compliance_rate": compliance_rate,
        "trend_badge": trend_badge,
        "trend": {
            "labels": [point["label"] for point in trend_points],
            "values": [point["value"] for point in trend_points],
        },
        "sources": {
            "labels": source_labels,
            "values": source_values,
        },
        "recent_activities": active_rows[:3],
    }


def dashboard():
    fuel_data = get_emission_records()
    overview = _build_overview_payload(fuel_data)
    risk = get_compliance_data()

    return render_template(
        "industry/dashboard.html",
        fuel_data=fuel_data,
        risk=risk,
        overview=overview,
        total_fuel=overview["total_fuel"],
    )


def fuel():
    return render_template("industry/fuel.html")


def emission():
    data = get_emissions_data()

    print("ROWS FOUND:", len(data))
    print(data)

    return render_template(
        "industry/emissions.html",
        data=data,
    )


def risk_monitor():
    data = calculate_risk_monitor()

    return render_template(
        "industry/risk_monitor.html",
        emissions=data["emissions"],
        total_diesel_emissions=data["total_diesel_emissions"],
        total_petrol_emissions=data["total_petrol_emissions"],
        total_emissions=data["total_emissions"],
        risk_level=data["risk_level"],
    )


def create_fuel_record():
    data = request.get_json(silent=True) or request.form

    fuel_type = data.get("fuel_type")
    quantity = data.get("quantity")
    unit = data.get("unit")
    notes = data.get("notes")

    if not fuel_type:
        flash("Fuel Type required", "danger")
        return redirect(url_for("industry.fuel"))

    if not quantity:
        flash("Quantity required", "danger")
        return redirect(url_for("industry.fuel"))

    record_id = save_fuel_record(
        {
            "fuel_type": fuel_type,
            "quantity": quantity,
            "unit": unit,
            "notes": notes,
        }
    )

    flash("Fuel record saved successfully!", "success")

    return redirect(url_for("industry.fuel"))


def calculate_risk_monitor():
    emissions = get_emission_records()

    total_diesel = 0
    total_petrol = 0
    total_coal = 0
    total_natural_gas = 0
    total_lpg = 0
    total_emissions = 0

    for row in emissions:
        emission = float(row["emissions"])

        total_emissions += emission

        fuel = str(row["fuel_type"]).lower()

        if fuel == "diesel":
            total_diesel += emission
        elif fuel == "petrol":
            total_petrol += emission
        elif fuel == "coal":
            total_coal += emission
        elif fuel in ("natural gas", "natural_gas", "gas"):
            total_natural_gas += emission
        elif fuel in ("lpg",):
            total_lpg += emission

    if total_emissions < 100:
        risk_level = "LOW"
    elif total_emissions < 500:
        risk_level = "MEDIUM"
    else:
        risk_level = "HIGH"

    save_risk(
        total_diesel,
        total_petrol,
        total_coal,
        total_natural_gas,
        total_lpg,
        total_emissions,
        risk_level,
    )

    return {
        "emissions": emissions,
        "total_diesel_emissions": round(total_diesel, 2),
        "total_petrol_emissions": round(total_petrol, 2),
        "total_coal_emissions": round(total_coal, 2),
        "total_natural_gas_emissions": round(total_natural_gas, 2),
        "total_lpg_emissions": round(total_lpg, 2),
        "total_emissions": round(total_emissions, 2),
        "risk_level": risk_level,
    }


def compliance_dashboard():
    records = get_compliance_data()

    print("CONTROLLER DATA:", records)  # debug check

    low_risk = sum(
        1 for r in records
        if float(r.get("emissions", 0) or 0) < 5
    )

    medium_risk = sum(
        1 for r in records
        if 5 <= float(r.get("emissions", 0) or 0) <= 15
    )

    high_risk = sum(
        1 for r in records
        if float(r.get("emissions", 0) or 0) > 15
    )

    total_petrol_emissions = 0
    total_diesel_emissions = 0
    total_coal_emissions = 0
    total_lpg_emissions = 0
    total_natural_gas_emissions = 0

    for r in records:
        try:
            emission = float(r.get("emissions", 0) or 0)
        except (TypeError, ValueError):
            emission = 0

        fuel = str(r.get("fuel_type", "")).strip().lower()

        if fuel == "diesel":
            total_diesel_emissions += emission
        elif fuel == "petrol":
            total_petrol_emissions += emission
        elif fuel == "coal":
            total_coal_emissions += emission
        elif fuel in ("natural gas", "natural_gas", "gas"):
            total_natural_gas_emissions += emission
        elif fuel == "lpg":
            total_lpg_emissions += emission

    total = (
        total_petrol_emissions +
        total_diesel_emissions +
        total_coal_emissions +
        total_lpg_emissions +
        total_natural_gas_emissions
    )

    petrol_percentage = round((total_petrol_emissions / total) * 100, 2) if total else 0
    diesel_percentage = round((total_diesel_emissions / total) * 100, 2) if total else 0
    coal_percentage = round((total_coal_emissions / total) * 100, 2) if total else 0
    lpg_percentage = round((total_lpg_emissions / total) * 100, 2) if total else 0
    natural_gas_percentage = round((total_natural_gas_emissions / total) * 100, 2) if total else 0

    print("Low:", low_risk)
    print("Medium:", medium_risk)
    print("High:", high_risk)

    return render_template(
        "industry/compliance.html",
        records=records,
        low_risk=low_risk,
        medium_risk=medium_risk,
        high_risk=high_risk,
        petrol_percentage=petrol_percentage,
        diesel_percentage=diesel_percentage,
        coal_percentage=coal_percentage,
        lpg_percentage=lpg_percentage,
        natural_gas_percentage=natural_gas_percentage,
    )
