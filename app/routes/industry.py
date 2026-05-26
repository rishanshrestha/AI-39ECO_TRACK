from flask import Blueprint, render_template

industry_bp = Blueprint("industry", __name__, url_prefix="/industry")


@industry_bp.get("/")
def dashboard():
    return render_template("industry/dashboard.html")
