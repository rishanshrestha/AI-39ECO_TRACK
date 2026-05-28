"""Auth controller: request handling and auth business logic."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets

import bcrypt
from authlib.integrations.base_client.errors import OAuthError
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_mail import Message
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import mail, oauth
from app.models import auth_model
from app.models import password_reset_token
from app.models.user import User

FORGOT_PASSWORD_WINDOW_SECONDS = 15 * 60
FORGOT_PASSWORD_MAX_REQUESTS = 5
RESET_TOKEN_EXPIRY_MINUTES = 30
_forgot_password_attempts = defaultdict(list)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _bcrypt_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("$2"):
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
    return check_password_hash(stored_hash, password)


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _is_password_valid(password: str) -> bool:
    if len(password) < 8:
        return False
    has_upper = any(char.isupper() for char in password)
    has_number = any(char.isdigit() for char in password)
    has_special = any(not char.isalnum() for char in password)
    return has_upper and has_number and has_special


def _is_rate_limited(remote_addr: str) -> bool:
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(seconds=FORGOT_PASSWORD_WINDOW_SECONDS)
    attempts = _forgot_password_attempts[remote_addr]
    attempts[:] = [stamp for stamp in attempts if stamp > recent_cutoff]
    if len(attempts) >= FORGOT_PASSWORD_MAX_REQUESTS:
        return True
    attempts.append(now)
    return False


def _extract_google_user_fields(user_info: dict) -> dict:
    email = _normalize_email(user_info.get("email", "") or "")
    google_id = str(user_info.get("sub", "") or "").strip()
    picture = (user_info.get("picture", "") or "").strip()

    raw_name = (user_info.get("name", "") or "").strip()
    if raw_name:
        name = raw_name
    elif email:
        name = email.split("@")[0]
    else:
        name = "Google User"

    return {
        "email": email,
        "name": name,
        "google_id": google_id or None,
        "avatar_url": picture or None,
        "email_verified": bool(user_info.get("email_verified", False)),
    }


def _complete_login_session(user: dict) -> None:
    login_user(User.from_row(user), remember=True)
    session.permanent = True
    session["user_id"] = user["id"]
    session["user_name"] = user.get("name") or "User"
    session["role"] = "user"


def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = _normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:
            flash("All fields are required.", "error")
            return render_template("signup.html", auth_layout=True)

        if len(name) < 2:
            flash("Please enter your full name.", "error")
            return render_template("signup.html", auth_layout=True)

        if not _EMAIL_RE.match(email):
            flash("Please enter a valid email address.", "error")
            return render_template("signup.html", auth_layout=True)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("signup.html", auth_layout=True)

        if not _is_password_valid(password):
            flash("Password must be at least 8 characters with uppercase, number, and symbol.", "error")
            return render_template("signup.html", auth_layout=True)

        if auth_model.email_exists(email):
            flash("An account with that email already exists.", "error")
            return render_template("signup.html", auth_layout=True)

        user_id = auth_model.create_local_user(name, email, _bcrypt_hash(password))
        login_user(User(user_id=user_id, username=name, email=email), remember=True)
        session.permanent = True
        session["user_id"] = user_id
        session["user_name"] = name
        flash("Registration successful.", "success")
        return redirect(url_for("dashboard.dashboard"))

    return render_template("signup.html", auth_layout=True)


def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("signup.html", auth_layout=True)


def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    if request.method == "POST":
        email = _normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html", auth_layout=True)

        if not _EMAIL_RE.match(email):
            flash("Please enter a valid email address.", "error")
            return render_template("login.html", auth_layout=True)

        user = auth_model.fetch_user_by_email(email)
        if not user or not _verify_password(password, user["password"]):
            flash("Invalid email or password.", "error")
            return render_template("login.html", auth_layout=True)

        login_user(User.from_row(user), remember=True)
        session.permanent = True
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        flash("Login successful.", "success")
        return redirect(url_for("dashboard.dashboard"))

    return render_template("login.html", auth_layout=True)


def login_google():
    google = oauth.create_client("google")
    client_id = google.client_id if google else None
    if not client_id:
        flash("Google login is not configured. Please contact the administrator.", "error")
        return redirect(url_for("auth.login"))

    forced_redirect_uri = current_app.config.get("GOOGLE_REDIRECT_URI", "").strip()
    redirect_uri = forced_redirect_uri or url_for("auth.google_callback", _external=True)
    current_app.logger.warning(
        "[OAuth Debug] google_callback endpoint=%s generated_redirect_uri=%s request_url_root=%s host_url=%s blueprint=%s",
        "auth.google_callback",
        redirect_uri,
        request.url_root,
        request.host_url,
        request.blueprint,
    )
    return google.authorize_redirect(redirect_uri)


def google_callback():
    google = oauth.create_client("google")
    if not google:
        flash("Google login is not configured. Please contact the administrator.", "error")
        return redirect(url_for("auth.login"))

    try:
        token = google.authorize_access_token()
        user_info = token.get("userinfo") or google.get("userinfo").json()
    except OAuthError:
        flash("Google sign-in failed. Please try again.", "error")
        return redirect(url_for("auth.login"))

    google_profile = _extract_google_user_fields(user_info)
    if not google_profile["email"]:
        flash("Unable to read email from Google account.", "error")
        return redirect(url_for("auth.login"))
    if not google_profile["email_verified"]:
        flash("Google account email is not verified.", "error")
        return redirect(url_for("auth.login"))

    user = auth_model.upsert_google_user(google_profile, _bcrypt_hash(secrets.token_urlsafe(32)))
    _complete_login_session(user)
    flash("Login successful.", "success")
    return redirect(url_for("dashboard.dashboard"))


def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    if request.method == "POST":
        email = _normalize_email(request.form.get("email", ""))
        generic_message = "If that email is registered, a reset link has been sent."

        try:
            if email:
                user = auth_model.fetch_user_by_email(email)
                if user:
                    raw_token = secrets.token_urlsafe(32)
                    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
                    expires_at = datetime.utcnow() + timedelta(hours=1)

                    password_reset_token.delete_for_user(user["id"])
                    password_reset_token.create(user["id"], token_hash, expires_at)

                    reset_url = url_for("auth.reset_password", token=raw_token, _external=True)
                    html_body = f"""
                    <div style="margin:0;padding:0;background:#0d1b2a;font-family:Arial,sans-serif;">
                      <div style="max-width:560px;margin:0 auto;padding:32px 20px;">
                        <div style="background:#132238;border:1px solid #1f3452;border-radius:14px;padding:28px;">
                          <h2 style="margin:0 0 10px;color:#ffffff;font-size:24px;">EcoTrack Password Reset</h2>
                          <p style="margin:0 0 18px;color:#cbd5e1;line-height:1.6;">
                            We received a request to reset your EcoTrack password.
                            Click the button below to set a new password.
                          </p>
                          <a href="{reset_url}" style="display:inline-block;background:#22c55e;color:#052e16;text-decoration:none;font-weight:700;padding:12px 20px;border-radius:10px;">
                            Reset Password
                          </a>
                          <p style="margin:18px 0 0;color:#94a3b8;font-size:13px;line-height:1.6;">
                            This link expires in 1 hour. If you did not request this, you can ignore this email.
                          </p>
                        </div>
                      </div>
                    </div>
                    """

                    try:
                        msg = Message(
                            subject="Reset Your EcoTrack Password",
                            sender=current_app.config["MAIL_USERNAME"],
                            recipients=[email],
                            html=html_body,
                        )
                        mail.send(msg)
                    except Exception as exc:
                        current_app.logger.error("Password reset email send failed: %s", exc)
                        flash("Could not send email. Please try again later.", "error")
                        return redirect(url_for("auth.forgot_password"))
        except Exception as exc:
            auth_model.rollback()
            current_app.logger.error("Forgot password flow failed: %s", exc)
            flash("Could not process your request. Please try again later.", "error")
            return redirect(url_for("auth.forgot_password"))

        flash(generic_message, "info")
        return redirect(url_for("auth.forgot_password"))

    return render_template("forgot_password.html", auth_layout=True)


def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    try:
        token_row = password_reset_token.find_by_hash(token_hash)
        if (
            not token_row
            or token_row.get("used_at") is not None
            or token_row.get("expires_at") is None
            or token_row["expires_at"] <= datetime.utcnow()
        ):
            flash("Invalid or expired reset link. Please request a new one.", "error")
            return redirect(url_for("auth.forgot_password"))

        if request.method == "POST":
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if password != confirm_password:
                flash("Passwords do not match.", "error")
                return render_template("reset_password.html", auth_layout=True, token=token)

            new_password_hash = generate_password_hash(password)
            auth_model.update_user_password(token_row["user_id"], new_password_hash)
            password_reset_token.mark_used_by_hash(token_hash, datetime.utcnow())
            flash("Password reset successfully! Please sign in.", "success")
            return redirect(url_for("auth.login"))
    except Exception as exc:
        auth_model.rollback()
        current_app.logger.error("Reset password flow failed: %s", exc)
        flash("Could not reset password. Please try again.", "error")
        return redirect(url_for("auth.forgot_password"))

    return render_template("reset_password.html", auth_layout=True, token=token)


def forgot_password_api():
    payload = request.get_json(silent=True) or {}
    email = _normalize_email(payload.get("email", ""))
    remote_addr = request.remote_addr or "unknown"

    if _is_rate_limited(remote_addr):
        return jsonify({"message": "Too many requests. Please try again shortly."}), 429

    generic_message = "If an account exists for this email, we've sent a password reset link."
    if not email:
        return jsonify({"message": generic_message})

    password_reset_token.ensure_table()
    user = auth_model.fetch_user_by_email(email)
    if user:
        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_reset_token(raw_token)
        password_reset_token.invalidate_active_for_user(user["id"])
        password_reset_token.create_with_ttl_minutes(user["id"], token_hash, RESET_TOKEN_EXPIRY_MINUTES)
        reset_link = url_for("auth.reset_password", token=raw_token, _external=True)
        print(f"[EcoTrack AI] Password reset link generated for {email}: {reset_link}")

    return jsonify({"message": generic_message})


def validate_reset_token_api():
    token = request.args.get("token", "").strip()
    if not token:
        return jsonify({"valid": False, "message": "Reset link is invalid or expired."}), 400

    token_hash = _hash_reset_token(token)
    password_reset_token.ensure_table()
    token_row = password_reset_token.find_valid_by_hash(token_hash)

    if not token_row:
        return jsonify({"valid": False, "message": "Reset link is invalid or expired."}), 400
    return jsonify({"valid": True})


def reset_password_api():
    payload = request.get_json(silent=True) or {}
    token = payload.get("token", "").strip()
    password = payload.get("password", "")
    confirm_password = payload.get("confirmPassword", "")

    if not token or not password or not confirm_password:
        return jsonify({"message": "All fields are required."}), 400

    if password != confirm_password:
        return jsonify({"message": "Passwords do not match."}), 400

    if not _is_password_valid(password):
        return jsonify({"message": "Password does not meet security requirements."}), 400

    token_hash = _hash_reset_token(token)
    password_reset_token.ensure_table()
    token_row = password_reset_token.find_valid_by_hash(token_hash)

    if not token_row:
        return jsonify({"message": "Reset link is invalid or expired."}), 400

    auth_model.update_user_password(token_row["user_id"], _bcrypt_hash(password))
    password_reset_token.mark_used_by_id(token_row["id"])
    password_reset_token.invalidate_active_for_user(token_row["user_id"])

    return jsonify({"message": "Password updated successfully."})


def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("role", None)
    logout_user()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("dashboard.landing"))


def bind_routes(auth_bp: Blueprint) -> None:
    auth_bp.add_url_rule("/register", view_func=register, methods=["GET", "POST"])
    auth_bp.add_url_rule("/signup", view_func=signup, methods=["GET"])
    auth_bp.add_url_rule("/login", view_func=login, methods=["GET", "POST"])
    auth_bp.add_url_rule("/login/google", view_func=login_google, methods=["GET"])
    auth_bp.add_url_rule("/login/google/callback", view_func=google_callback, methods=["GET"])
    auth_bp.add_url_rule("/forgot-password", view_func=forgot_password, methods=["GET", "POST"])
    auth_bp.add_url_rule("/reset-password/<token>", view_func=reset_password, methods=["GET", "POST"])
    auth_bp.add_url_rule("/api/auth/forgot-password", view_func=forgot_password_api, methods=["POST"])
    auth_bp.add_url_rule("/api/auth/reset-password/validate", view_func=validate_reset_token_api, methods=["GET"])
    auth_bp.add_url_rule("/api/auth/reset-password", view_func=reset_password_api, methods=["POST"])
    auth_bp.add_url_rule("/logout", view_func=login_required(logout), methods=["GET"])
