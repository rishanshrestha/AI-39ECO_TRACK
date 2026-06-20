from flask import redirect, url_for


def index():
    # Keep any legacy entry point pointed at the live, data-backed reports page.
    return redirect(url_for("reports.reports_page"), code=302)
