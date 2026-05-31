from datetime import datetime


class TransportFootprint:
    """
    Transport Carbon Footprint Model
    (Non-ORM version)
    """

    EMISSION_FACTORS = {
        "car": 0.192,
        "bus": 0.105,
        "motorcycle": 0.103,
        "train": 0.041,
        "bicycle": 0.0,
        "electric_car": 0.053,
        "electric_bus": 0.030
    }

    def __init__(
        self,
        user_id,
        transport_mode,
        distance_km,
        travel_date=None
    ):
        self.user_id = user_id
        self.transport_mode = transport_mode.lower()
        self.distance_km = float(distance_km)
        self.travel_date = travel_date or datetime.now().date()

        self.co2_emission = self.calculate_co2()

    def calculate_co2(self):
        """
        Calculate CO2 emission in kg
        """
        factor = self.EMISSION_FACTORS.get(
            self.transport_mode,
            0
        )

        return round(self.distance_km * factor, 2)

    def to_dict(self):
        return {
            "user_id": self.user_id,
            "transport_mode": self.transport_mode,
            "distance_km": self.distance_km,
            "co2_emission": self.co2_emission,
            "travel_date": str(self.travel_date)
        }

    def __str__(self):
        return (
            f"TransportFootprint("
            f"user_id={self.user_id}, "
            f"transport={self.transport_mode}, "
            f"distance={self.distance_km} km, "
            f"co2={self.co2_emission} kg)"
        )