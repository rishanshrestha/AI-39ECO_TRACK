from flask import render_template


def leaderboard():
    return render_template("engagement/leaderboard.html")


def achievements():
    return render_template("engagement/achievements.html")

