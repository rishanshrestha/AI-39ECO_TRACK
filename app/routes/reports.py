from flask import Blueprint, render_template

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


@reports_bp.get("/")
def index():
    return render_template("reports/index.html")
