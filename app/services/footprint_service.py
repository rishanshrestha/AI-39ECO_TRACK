"""
Carbon footprint calculation services.
"""

def calculate_transport_footprint(distance):
    """
    Calculate transport carbon footprint.

    Formula:
    0.21 kg CO₂ per km
    """

    emission_factor = 0.21

    return round(distance * emission_factor, 2)