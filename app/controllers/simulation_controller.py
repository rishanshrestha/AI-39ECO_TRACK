from flask import render_template


def simulator():
    return render_template("simulation/simulator.html")


def goals():
    return render_template("simulation/goals.html")
