from flask import Blueprint

from app.controllers.pdf_controller import export_pdf
from app.controllers.reports_controller import reports_page

reports_bp = Blueprint("reports", __name__)
reports_bp.add_url_rule("/reports", view_func=reports_page, methods=["GET"])
reports_bp.add_url_rule("/reports/", view_func=reports_page, methods=["GET"])
reports_bp.add_url_rule("/export-pdf", view_func=export_pdf, methods=["GET"])
# Backward-compatible alias used by the sidebar shortcut.
reports_bp.add_url_rule("/reports/export", view_func=export_pdf, methods=["GET"])
