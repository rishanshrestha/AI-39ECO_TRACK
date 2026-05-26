from datetime import datetime
from flask import request, jsonify
from app.models.transport_model import TransportModel


class TransportController:

    @staticmethod
    def add_transport_entry():

        try:

            print("API CALLED")

            data = request.get_json()

            print("DATA =", data)

            if not data:

                return jsonify({
                    "error": "No JSON received"
                }), 400

            user_id = data.get("user_id")
            transport_type = data.get("transport_type")
            distance = data.get("distance")
            emission = data.get("emission")
            
            
            print(user_id)
            print(transport_type)
            print(distance)
            print(emission)
          

            TransportModel.add_transport(
                user_id,
                transport_type,
                distance,
                emission
            )

            return jsonify({
                "success": True,
                "message": "Data inserted"
            })

        except Exception as e:

            print("ERROR =", e)

            return jsonify({
                "error": str(e)
            }), 500