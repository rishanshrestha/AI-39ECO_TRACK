from flask import render_template


def landing():
    return render_template("landing.html")


def dashboard():
    return render_template("dashboard.html")
