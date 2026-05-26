from flask import Blueprint, render_template

ai_bp = Blueprint("ai", __name__, url_prefix="/ai")


@ai_bp.get("/")
def insights():
    return render_template("ai/insights.html")


@ai_bp.get("/prediction")
def prediction():
    return render_template("ai/prediction.html")


@ai_bp.get("/forecast")
def forecast():
    return render_template("ai/forecast.html")


@ai_bp.get("/recommendations")
def recommendations():
    return render_template("ai/recommendations.html")


@ai_bp.get("/anomaly")
def anomaly():
    return render_template("ai/anomaly.html")
