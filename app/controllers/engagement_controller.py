from flask import render_template


def leaderboard(initial_tab: str = "quiz"):
    return render_template("engagement/leaderboard.html", initial_tab=initial_tab)


def achievements():
    return leaderboard("achievements")

