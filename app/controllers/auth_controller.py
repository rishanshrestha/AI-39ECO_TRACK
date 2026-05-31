from flask import request, redirect, url_for, session, flash
from app.extensions import mysql, bcrypt

class AuthController:

    @staticmethod
    def register():
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]

        hashed = bcrypt.generate_password_hash(password).decode("utf-8")

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO users(username,email,password,role) VALUES(%s,%s,%s,%s)",
            (username, email, hashed, "user")
        )
        mysql.connection.commit()
        cur.close()

        flash("Registered successfully", "success")
        return redirect(url_for("auth.login"))

    @staticmethod
    def login():
        email = request.form["email"]
        password = request.form["password"]

        cur = mysql.connection.cursor()
        cur.execute("SELECT id,username,email,password,role FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()

        if user and bcrypt.check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["role"] = user[4]
            session["logged_in"] = True
            return redirect(url_for("dashboards.dashboards"))

        flash("Invalid credentials", "danger")
        return redirect(url_for("auth.login"))