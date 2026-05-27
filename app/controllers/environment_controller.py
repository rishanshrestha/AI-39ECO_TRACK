from flask import render_template


def aqi():
    return render_template("environment/aqi.html")
