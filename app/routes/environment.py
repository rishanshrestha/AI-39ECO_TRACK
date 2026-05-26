from flask import Blueprint, render_template

environment_bp = Blueprint("environment", __name__, url_prefix="/environment")


@environment_bp.get("/")
def aqi():
    return render_template("environment/aqi.html")
