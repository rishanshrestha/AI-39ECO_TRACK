from flask import Blueprint, flash, render_template, session, url_for, redirect
from flask_login import login_required

from app.controllers import dashboard_controller

dashboards_bp = Blueprint("dashboards", __name__)


@dashboards_bp.route("/dashboard")
def dashboards():

    if "user_id" not in session:
        return redirect(url_for("auth.login"))

    return render_template(
        "dashboard/dashboards.html",
        username=session.get("username")
    )