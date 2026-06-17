from flask import render_template




def goals():
    return render_template("simulation/goals.html")


def create_goal():
    return render_template("simulation/create_goal.html")