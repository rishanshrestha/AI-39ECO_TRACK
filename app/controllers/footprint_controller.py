from flask import render_template


def index():
    return render_template("footprint/carbon_overview.html")


def electricity():
    return render_template("footprint/electricity.html")


def transport():
    return render_template("footprint/transport.html")


def food():
    return render_template("footprint/food.html")


def trends():
    return render_template("footprint/trends.html")
