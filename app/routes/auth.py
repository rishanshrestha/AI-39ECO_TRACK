"""Authentication routes for EcoTrack AI."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import secrets

import bcrypt
from authlib.integrations.base_client.errors import OAuthError
from flask_mail import Message
from pymysql.err import IntegrityError
from flask import current_app
from flask_login import current_user, login_required, login_user, logout_user
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import mail, mysql, oauth
from app.models.user import User

auth_bp = Blueprint("auth", __name__)

FORGOT_PASSWORD_WINDOW_SECONDS = 15 * 60
FORGOT_PASSWORD_MAX_REQUESTS = 5
RESET_TOKEN_EXPIRY_MINUTES = 30
_forgot_password_attempts = defaultdict(list)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _is_valid_email(email: str) -> bool:
    if not email or " " in email:
        return False
    local_part, separator, domain_part = email.partition("@")
    if not separator or not local_part or not domain_part:
        return False
    if "." not in domain_part:
        return False
    if local_part.startswith(".") or local_part.endswith("."):
        return False
    if domain_part.startswith(".") or domain_part.endswith("."):
        return False
    if ".." in local_part or ".." in domain_part:
        return False
    return True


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


def _ensure_password_reset_table(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            token_hash CHAR(64) NOT NULL,
            expires_at DATETIME NOT NULL,
            used_at DATETIME NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_prt_user_id (user_id),
            INDEX idx_prt_token_hash (token_hash),
            INDEX idx_prt_expires_at (expires_at),
            CONSTRAINT fk_prt_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )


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


def _fetch_user_by_email_or_google_id(cursor, email: str, google_id: str | None) -> dict | None:
    if google_id:
        cursor.execute(
            """
            SELECT id, name, email, username, avatar_url, google_id, oauth_provider
            FROM users
            WHERE google_id = %s OR email = %s
            LIMIT 1
            """,
            (google_id, email),
        )
    else:
        cursor.execute(
            """
            SELECT id, name, email, username, avatar_url, google_id, oauth_provider
            FROM users
            WHERE email = %s
            LIMIT 1
            """,
            (email,),
        )
    return cursor.fetchone()


def _sync_existing_google_user(cursor, user: dict, google_profile: dict) -> dict:
    updates = []
    params = []

    if google_profile["google_id"] and not user.get("google_id"):
        updates.append("google_id = %s")
        params.append(google_profile["google_id"])

    if user.get("oauth_provider") != "google":
        updates.append("oauth_provider = %s")
        params.append("google")

    current_name = (user.get("name") or "").strip()
    if google_profile["name"] and (not current_name or current_name == "Google User"):
        updates.append("name = %s")
        params.append(google_profile["name"])

    if google_profile["avatar_url"] and google_profile["avatar_url"] != user.get("avatar_url"):
        updates.append("avatar_url = %s")
        params.append(google_profile["avatar_url"])

    if updates:
        params.append(user["id"])
        cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s", tuple(params))

    merged_user = dict(user)
    merged_user.update(
        {
            "name": google_profile["name"] or user.get("name") or "Google User",
            "google_id": google_profile["google_id"] or user.get("google_id"),
            "oauth_provider": "google",
            "avatar_url": google_profile["avatar_url"] or user.get("avatar_url"),
        }
    )
    return merged_user


def _create_google_user(cursor, google_profile: dict) -> dict:
    generated_password = _bcrypt_hash(secrets.token_urlsafe(32))
    cursor.execute(
        """
        INSERT INTO users (name, email, password, google_id, oauth_provider, avatar_url)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            google_profile["name"],
            google_profile["email"],
            generated_password,
            google_profile["google_id"],
            "google",
            google_profile["avatar_url"],
        ),
    )
    return {
        "id": cursor.lastrowid,
        "name": google_profile["name"],
        "email": google_profile["email"],
        "google_id": google_profile["google_id"],
        "oauth_provider": "google",
        "avatar_url": google_profile["avatar_url"],
    }


def _upsert_google_user(google_profile: dict) -> dict:
    cursor = mysql.connection.cursor()
    try:
        user = _fetch_user_by_email_or_google_id(
            cursor=cursor,
            email=google_profile["email"],
            google_id=google_profile["google_id"],
        )
        if user:
            merged_user = _sync_existing_google_user(cursor, user, google_profile)
            mysql.connection.commit()
            return merged_user

        created_user = _create_google_user(cursor, google_profile)
        mysql.connection.commit()
        return created_user
    except IntegrityError:
        mysql.connection.rollback()
        cursor.execute(
            """
            SELECT id, name, email, username, avatar_url, google_id, oauth_provider
            FROM users
            WHERE email = %s
            LIMIT 1
            """,
            (google_profile["email"],),
        )
        user = cursor.fetchone()
        if not user:
            raise
        merged_user = _sync_existing_google_user(cursor, user, google_profile)
        mysql.connection.commit()
        return merged_user
    finally:
        cursor.close()


def _complete_login_session(user: dict) -> None:
    login_user(User.from_row(user))
    session["user_id"] = user["id"]
    session["user_name"] = user.get("name") or "User"
    session["role"] = "user"


@auth_bp.route("/register", methods=["GET", "POST"])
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

        if not _is_valid_email(email):
            flash("Please enter a valid email address.", "error")
            return render_template("signup.html", auth_layout=True)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("signup.html", auth_layout=True)

        if not _is_password_valid(password):
            flash("Password must be at least 8 characters with uppercase, number, and symbol.", "error")
            return render_template("signup.html", auth_layout=True)

        cursor = mysql.connection.cursor()
        try:
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            existing_user = cursor.fetchone()
            if existing_user:
                flash("An account with that email already exists.", "error")
                return render_template("signup.html", auth_layout=True)

            password_hash = _bcrypt_hash(password)
            cursor.execute(
                """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, password_hash),
            )
            user_id = cursor.lastrowid
            mysql.connection.commit()
        finally:
            cursor.close()

        login_user(User(user_id=user_id, username=name, email=email))
        session["user_id"] = user_id
        session["user_name"] = name
        flash("Registration successful.", "success")
        return redirect(url_for("dashboard.dashboard"))

    return render_template("signup.html", auth_layout=True)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        email = _normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "1"

        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html", auth_layout=True)

        if not _is_valid_email(email):
            flash("Please enter a valid email address.", "error")
            return render_template("login.html", auth_layout=True)

        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                "SELECT id, name, email, password FROM users WHERE email = %s",
                (email,),
            )
            user = cursor.fetchone()
        finally:
            cursor.close()

        if not user or not _verify_password(password, user["password"]):
            flash("Invalid email or password.", "error")
            return render_template("login.html", auth_layout=True)

        login_user(User.from_row(user), remember=remember)
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        flash("Login successful.", "success")
        return redirect(url_for("dashboard.dashboard"))

    return render_template("login.html", auth_layout=True)


@auth_bp.get("/login/google")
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


@auth_bp.get("/login/google/callback")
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

    user = _upsert_google_user(google_profile)
    _complete_login_session(user)

    flash("Login successful.", "success")
    return redirect(url_for("dashboard.dashboard"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = _normalize_email(request.form.get("email", ""))
        generic_message = "If that email is registered, a reset link has been sent."
        conn = None
        cursor = None

        try:
            if email:
                conn = mysql.connection
                cursor = conn.cursor()
                cursor.execute("SELECT id, email FROM users WHERE email = %s LIMIT 1", (email,))
                user = cursor.fetchone()

                if user:
                    raw_token = secrets.token_urlsafe(32)
                    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
                    expires_at = datetime.utcnow() + timedelta(hours=1)

                    cursor.execute("DELETE FROM password_reset_tokens WHERE user_id = %s", (user["id"],))
                    cursor.execute(
                        """
                        INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, used_at)
                        VALUES (%s, %s, %s, NULL)
                        """,
                        (user["id"], token_hash, expires_at),
                    )
                    conn.commit()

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
            if conn:
                conn.rollback()
            current_app.logger.error("Forgot password flow failed: %s", exc)
            flash("Could not process your request. Please try again later.", "error")
            return redirect(url_for("auth.forgot_password"))
        finally:
            if cursor:
                cursor.close()

        flash(generic_message, "info")
        return redirect(url_for("auth.forgot_password"))

    return render_template("forgot_password.html", auth_layout=True)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    conn = None
    cursor = None

    try:
        conn = mysql.connection
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT user_id, expires_at, used_at
            FROM password_reset_tokens
            WHERE token_hash = %s
            LIMIT 1
            """,
            (token_hash,),
        )
        token_row = cursor.fetchone()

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
            cursor.execute(
                "UPDATE users SET password = %s WHERE id = %s",
                (new_password_hash, token_row["user_id"]),
            )
            cursor.execute(
                "UPDATE password_reset_tokens SET used_at = %s WHERE token_hash = %s",
                (datetime.utcnow(), token_hash),
            )
            conn.commit()
            flash("Password reset successfully! Please sign in.", "success")
            return redirect(url_for("auth.login"))
    except Exception as exc:
        if conn:
            conn.rollback()
        current_app.logger.error("Reset password flow failed: %s", exc)
        flash("Could not reset password. Please try again.", "error")
        return redirect(url_for("auth.forgot_password"))
    finally:
        if cursor:
            cursor.close()

    return render_template("reset_password.html", auth_layout=True, token=token)


@auth_bp.post("/api/auth/forgot-password")
def forgot_password_api():
    payload = request.get_json(silent=True) or {}
    email = _normalize_email(payload.get("email", ""))
    remote_addr = request.remote_addr or "unknown"

    if _is_rate_limited(remote_addr):
        return jsonify({"message": "Too many requests. Please try again shortly."}), 429

    generic_message = (
        "If an account exists for this email, we've sent a password reset link."
    )
    if not email:
        return jsonify({"message": generic_message})

    cursor = mysql.connection.cursor()
    try:
        _ensure_password_reset_table(cursor)
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        if user:
            raw_token = secrets.token_urlsafe(32)
            token_hash = _hash_reset_token(raw_token)
            cursor.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = UTC_TIMESTAMP()
                WHERE user_id = %s AND used_at IS NULL
                """,
                (user["id"],),
            )
            cursor.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
                VALUES (%s, %s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s MINUTE))
                """,
                (user["id"], token_hash, RESET_TOKEN_EXPIRY_MINUTES),
            )
            mysql.connection.commit()

            reset_link = url_for("auth.reset_password", token=raw_token, _external=True)
            print(f"[EcoTrack AI] Password reset link generated for {email}: {reset_link}")
    finally:
        cursor.close()

    return jsonify({"message": generic_message})


@auth_bp.get("/api/auth/reset-password/validate")
def validate_reset_token_api():
    token = request.args.get("token", "").strip()
    if not token:
        return jsonify({"valid": False, "message": "Reset link is invalid or expired."}), 400

    token_hash = _hash_reset_token(token)
    cursor = mysql.connection.cursor()
    try:
        _ensure_password_reset_table(cursor)
        cursor.execute(
            """
            SELECT id
            FROM password_reset_tokens
            WHERE token_hash = %s
              AND used_at IS NULL
              AND expires_at > UTC_TIMESTAMP()
            LIMIT 1
            """,
            (token_hash,),
        )
        token_row = cursor.fetchone()
    finally:
        cursor.close()

    if not token_row:
        return jsonify({"valid": False, "message": "Reset link is invalid or expired."}), 400
    return jsonify({"valid": True})


@auth_bp.post("/api/auth/reset-password")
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
    cursor = mysql.connection.cursor()
    try:
        _ensure_password_reset_table(cursor)
        cursor.execute(
            """
            SELECT id, user_id
            FROM password_reset_tokens
            WHERE token_hash = %s
              AND used_at IS NULL
              AND expires_at > UTC_TIMESTAMP()
            LIMIT 1
            """,
            (token_hash,),
        )
        token_row = cursor.fetchone()

        if not token_row:
            return jsonify({"message": "Reset link is invalid or expired."}), 400

        new_password_hash = _bcrypt_hash(password)
        cursor.execute(
            "UPDATE users SET password = %s WHERE id = %s",
            (new_password_hash, token_row["user_id"]),
        )
        cursor.execute(
            "UPDATE password_reset_tokens SET used_at = UTC_TIMESTAMP() WHERE id = %s",
            (token_row["id"],),
        )
        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = UTC_TIMESTAMP()
            WHERE user_id = %s AND used_at IS NULL
            """,
            (token_row["user_id"],),
        )
        mysql.connection.commit()
    finally:
        cursor.close()

    return jsonify({"message": "Password updated successfully."})


@auth_bp.get("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("dashboard.landing"))
