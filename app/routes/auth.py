from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.routes.main_routes import login_required
from flask_login import login_user, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app.utils.db import get_db_connection
from app.models.user import User, get_user_by_email, get_user_by_id
from app.controllers.auth_controller import AuthController
from app import get_user_by_id, login_manager
from app.extensions import oauth


auth_bp = Blueprint("auth", __name__)


# ---------------- REGISTER ----------------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")

        # VALIDATION
        if not username or not email or not password or not confirm_password:

            flash(
                "All fields are required.",
                "danger"
            )

            return redirect(
                url_for("auth.register")
            )

        # PASSWORD MATCH
        if password != confirm_password:

            flash(
                "Passwords do not match.",
                "danger"
            )

            return redirect(
                url_for("auth.register")
            )

        try:

            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            # CHECK EMAIL EXISTS
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            existing_user = cursor.fetchone()

            if existing_user:

                cursor.close()
                conn.close()

                flash(
                    "Email already exists.",
                    "danger"
                )

                return redirect(
                    url_for("auth.register")
                )

            # HASH PASSWORD
            hashed_password = generate_password_hash(password)

            # INSERT USER
            cursor.execute(
                """
                INSERT INTO users
                (username, email, password, role)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    username,
                    email,
                    hashed_password,
                    "user"
                )
            )

            conn.commit()

            # GET INSERTED USER ID
            user_id = cursor.lastrowid

            # CREATE USER OBJECT
            user_obj = User(
                id=user_id,
                username=username,
                email=email,
                password=hashed_password,
                role="user"
            )

            cursor.close()
            conn.close()

            # AUTO LOGIN
            login_user(user_obj)

            flash(
                "Registration successful.",
                "success"
            )

            # REDIRECT TO LANDING
            return redirect(
                url_for("auth.login")
            )

        except Exception as e:

            flash(
                f"Error: {str(e)}",
                "danger"
            )

            return redirect(
                url_for("auth.register")
            )

    return render_template("register.html")

# ---------------- LOGIN ----------------
@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    # Already logged in
    if session.get("user_id"):
        return redirect(url_for("dashboards.dashboards"))

    if request.method == "POST":

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and Password are required.", "warning")
            return render_template("login.html")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email=%s",
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if not user:
            flash("User not found.", "danger")
            return render_template("login.html")

        if not check_password_hash(user["password"], password):
            flash("Invalid password.", "danger")
            return render_template("login.html")

        # Save session
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["email"] = user["email"]

        flash("Login Successful!", "success")

        return redirect(url_for("dashboards.dashboards"))

    return render_template("login.html")

# ---------------- LOGOUT ----------------
@auth_bp.route("/logout")
def logout():

    logout_user()
    session.clear()
    
    flash("Logged out successfully.", "info")
    
    return redirect(url_for("dashboard.landing"))




#-----------------forgot password----------------
@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email")

        user = User.find_by_email(email)

        if user:
            session["reset_email"] = email   # store temporarily
            return redirect(url_for("auth.reset_password"))
        else:
            return "Email not found", 404

    return render_template("forgot_password.html")



#-----------------reset password----------------
@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    email = session.get("reset_email")

    if not email:
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")

        if new_password != confirm_password:
            return "Passwords do not match", 400

        User.update_password(email, new_password)

        session.pop("reset_email", None)

        return "Password has been reset successfully"

    return render_template("reset_password.html")



#-----------------Google OAuth Login----------------
@auth_bp.route("/login/google")
def login_google():

    google = oauth.create_client("google")

    redirect_uri = url_for(
        "auth.google_callback",
        _external=True
    )

    return google.authorize_redirect(
        redirect_uri
    )
    

#-----------------Google OAuth Callback----------------
@auth_bp.route("/authorize/google")
def google_callback():

    google = oauth.create_client("google")

    token = google.authorize_access_token()

    user_info = token.get("userinfo")

    print(user_info)

    return redirect(url_for("auth.login"))    