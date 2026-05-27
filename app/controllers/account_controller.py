"""Account/profile/settings/help controllers."""
from __future__ import annotations

import csv
import io
import re
import uuid
from pathlib import Path

import bcrypt
from flask import current_app, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user, logout_user
from werkzeug.utils import secure_filename

from app.models import account_model

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
ALLOWED_AVATAR_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def _is_password_valid(password: str) -> bool:
    if len(password) < 8:
        return False
    has_upper = any(char.isupper() for char in password)
    has_number = any(char.isdigit() for char in password)
    has_special = any(not char.isalnum() for char in password)
    return has_upper and has_number and has_special


def _verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("$2"):
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
    return False


def _save_avatar(file_storage, user_id: str) -> str:
    suffix = Path(file_storage.filename or "").suffix.lower()
    if suffix not in ALLOWED_AVATAR_EXTS:
        raise ValueError("Profile photo must be jpg, jpeg, png, webp, or gif.")
    filename = secure_filename(f"u{user_id}_{uuid.uuid4().hex[:12]}{suffix}")
    upload_dir = Path(current_app.static_folder) / "uploads" / "avatars"
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(upload_dir / filename)
    return f"/static/uploads/avatars/{filename}"


def settings_page():
    prefs = account_model.fetch_preferences(current_user.id) or {}
    notif = account_model.fetch_notifications(current_user.id) or {}
    return render_template("settings.html", prefs=prefs, notif=notif)


def update_profile():
    display_name = request.form.get("display_name", "").strip()
    username = request.form.get("username", "").strip()

    errors: dict[str, str] = {}
    if not display_name:
        errors["display_name"] = "Display name is required."
    if not USERNAME_RE.match(username):
        errors["username"] = "Username must be 3-20 chars, letters/numbers/underscore only."
    elif account_model.username_taken(username, current_user.id):
        errors["username"] = "That username is already taken."

    avatar_url = None
    profile_photo = request.files.get("profile_photo")
    if profile_photo and profile_photo.filename:
        try:
            avatar_url = _save_avatar(profile_photo, str(current_user.id))
        except ValueError as exc:
            errors["profile_photo"] = str(exc)

    if errors:
        return jsonify({"ok": False, "errors": errors}), 400

    account_model.update_profile(current_user.id, display_name, username, avatar_url=avatar_url)
    session["user_name"] = display_name
    return jsonify(
        {
            "ok": True,
            "message": "Profile updated",
            "user": {
                "display_name": display_name,
                "username": username,
                "avatar_url": avatar_url or current_user.avatar_url,
                "initials": username[:2].upper(),
            },
        }
    )


def update_settings_section():
    section = request.form.get("section", "").strip()
    user_row = account_model.fetch_user_account(current_user.id)

    if section == "account":
        display_name = request.form.get("display_name", "").strip()
        username = request.form.get("username", "").strip()
        if not display_name:
            flash("Display name is required.", "error")
            return redirect(url_for("account.settings"))
        if not USERNAME_RE.match(username):
            flash("Username must be 3-20 chars, letters/numbers/underscore only.", "error")
            return redirect(url_for("account.settings"))
        if account_model.username_taken(username, current_user.id):
            flash("That username is already taken.", "error")
            return redirect(url_for("account.settings"))
        account_model.update_profile(current_user.id, display_name, username)
        session["user_name"] = display_name
        flash("Account details saved.", "success")

    elif section == "password":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not user_row or not _verify_password(current_password, user_row.get("password", "")):
            flash("Current password is incorrect.", "error")
            return redirect(url_for("account.settings"))
        if new_password != confirm_password:
            flash("New password and confirmation do not match.", "error")
            return redirect(url_for("account.settings"))
        if not _is_password_valid(new_password):
            flash("Password must be at least 8 chars with uppercase, number, and symbol.", "error")
            return redirect(url_for("account.settings"))

        password_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        cursor = account_model.create_cursor()
        try:
            cursor.execute("UPDATE users SET password = %s WHERE id = %s", (password_hash, current_user.id))
            account_model.commit()
        finally:
            cursor.close()
        flash("Password updated.", "success")

    elif section == "preferences":
        account_model.upsert_preferences(
            current_user.id,
            request.form.get("default_view", "personal"),
            request.form.get("co2_unit", "kg"),
            request.form.get("date_format", "DD/MM/YYYY"),
        )
        flash("Preferences saved.", "success")

    elif section == "notifications":
        account_model.upsert_notifications(
            current_user.id,
            1 if request.form.get("weekly_summary") else 0,
            1 if request.form.get("alert_notifications") else 0,
            1 if request.form.get("goal_notifications") else 0,
        )
        flash("Notification preferences saved.", "success")

    elif section == "privacy":
        account_model.upsert_privacy(current_user.id, 1 if request.form.get("is_public") else 0)
        flash("Privacy settings saved.", "success")

    return redirect(url_for("account.settings"))


def delete_account():
    confirm = request.form.get("confirm_delete", "")
    if confirm != "DELETE":
        flash("Type DELETE to confirm account deletion.", "error")
        return redirect(url_for("account.settings"))

    account_model.delete_account_everything(current_user.id)
    logout_user()
    session.clear()
    flash("Your account has been deleted.", "info")
    return redirect(url_for("dashboard.landing"))


def download_data():
    rows = account_model.fetch_activity_rows(current_user.id)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["id", "category", "co2_kg", "activity_date", "notes", "created_at"])
    for row in rows:
        writer.writerow([
            row.get("id"), row.get("category"), row.get("co2_kg"), row.get("activity_date"), row.get("notes"), row.get("created_at")
        ])
    mem = io.BytesIO(stream.getvalue().encode("utf-8"))
    mem.seek(0)
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="ecotrack_activity_export.csv")


def clear_activity_data():
    confirm = request.form.get("confirm_clear", "")
    if confirm != "CLEAR":
        flash("Type CLEAR to confirm activity deletion.", "error")
        return redirect(url_for("account.settings"))
    account_model.clear_activity_rows(current_user.id)
    flash("All activity data cleared.", "success")
    return redirect(url_for("account.settings"))


def whats_new_page():
    entries = [
        {
            "version": "v2.9.0",
            "date": "May 24, 2026",
            "title": "Sharper AI Insight Layer",
            "badge": "New Feature",
            "changes": ["AI weighted score now adapts to behavior patterns.", "Personalized reduction tips appear directly on dashboard.", "Faster insight loading for weekly trend summaries."],
            "is_new": True,
        },
        {
            "version": "v2.8.3",
            "date": "May 05, 2026",
            "title": "Forecast Confidence Upgrade",
            "badge": "Improvement",
            "changes": ["6-month forecast now includes tighter confidence bands.", "Seasonal adjustments improved for transport activities.", "Forecast chart hover details are clearer on mobile."],
            "is_new": False,
        },
        {
            "version": "v2.8.1",
            "date": "April 17, 2026",
            "title": "Anomaly Detection Stability",
            "badge": "Bug Fix",
            "changes": ["Fixed duplicate anomaly alerts on rapid activity logs.", "Resolved false spikes when date format changed.", "Improved background model refresh reliability."],
            "is_new": False,
        },
    ]
    return render_template("whats_new.html", entries=entries)


def help_page():
    return render_template("help.html")


def help_contact():
    subject = request.form.get("subject", "General")
    message = request.form.get("message", "").strip()
    if not message:
        flash("Message is required.", "error")
        return redirect(url_for("account.help"))
    account_model.create_support_ticket(current_user.id, subject, message)
    flash("Support request submitted. Our team will reach out soon.", "success")
    return redirect(url_for("account.help"))
