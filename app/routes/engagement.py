from flask import Blueprint
from app.controllers.engagement_controller import leaderboard, achievements

engagement_bp = Blueprint(
    "engagement",
    __name__
)

@engagement_bp.route('/leaderboard')
def leaderboard_route():
    return leaderboard()


@engagement_bp.route('/achievements')
def achievements_route():
    return achievements()

