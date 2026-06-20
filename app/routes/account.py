from flask import Blueprint
from flask_login import login_required

from app.controllers import account_controller

account_bp = Blueprint("account", __name__)

account_bp.add_url_rule("/profile/update", view_func=login_required(account_controller.update_profile), methods=["POST"])
account_bp.add_url_rule("/settings", view_func=login_required(account_controller.settings_page), methods=["GET"], endpoint="settings")
account_bp.add_url_rule("/settings", view_func=login_required(account_controller.update_settings_section), methods=["POST"], endpoint="settings_update")
account_bp.add_url_rule("/settings/delete-account", view_func=login_required(account_controller.delete_account), methods=["POST"])
account_bp.add_url_rule("/settings/download-data", view_func=login_required(account_controller.download_data), methods=["GET"])
account_bp.add_url_rule("/settings/clear-activity", view_func=login_required(account_controller.clear_activity_data), methods=["POST"])
account_bp.add_url_rule("/whats-new", view_func=login_required(account_controller.whats_new_page), methods=["GET"], endpoint="whats_new")
account_bp.add_url_rule("/help", view_func=login_required(account_controller.help_page), methods=["GET"], endpoint="help")
account_bp.add_url_rule("/help/contact", view_func=login_required(account_controller.help_contact), methods=["POST"])
