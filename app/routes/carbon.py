from flask import Blueprint, render_template, request, jsonify
from app.controllers.carbon_controller import TransportController

carbon_bp = Blueprint('carbon', __name__)
records = []

# carbon Dashaboard page 
@carbon_bp.route('/carbon', methods=['GET'])
def carbon_dashboard():
    return render_template('footprint/index.html')


# Transport page 
@carbon_bp.route('/carbon/transport', methods=['GET'])
def transport_page():
    return render_template('footprint/transport.html')

# API endpoint to add transport API
@carbon_bp.route('/api/transport', methods=['GET', 'POST'])
def add_transport():

    if request.method == 'POST':
        return TransportController.add_transport_entry()

    return jsonify({
        "status": "success",
        "message": "Transport API is running"
    }), 200