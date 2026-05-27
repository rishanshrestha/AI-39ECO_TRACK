from flask import render_template


def insights():
    return render_template("ai/insights.html")


def prediction():
    return render_template("ai/prediction.html")


def forecast():
    return render_template("ai/forecast.html")


def recommendations():
    return render_template("ai/recommendations.html")


def anomaly():
    return render_template("ai/anomaly.html")
