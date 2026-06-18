from __future__ import annotations

from flask import current_app

from app.controllers.base_controller import BaseController
from app.models.simulator_model import SimulatorModel


FUEL_COST_PER_KG_CO2 = 0.32


class SimulatorController(BaseController):
    """Derives read-only habit simulation payloads."""

    VALID_DIETS = {"omnivore", "vegetarian", "vegan"}

    def __init__(self) -> None:
        self.model = SimulatorModel()

    @staticmethod
    def _clamp_score(value: float) -> int:
        return int(round(max(0.0, min(100.0, value))))

    def _score_for_total(self, total_kg: float) -> int:
        score = 100.0 - ((float(total_kg) / 20.0) * 100.0)
        return self._clamp_score(score)

    def _fuel_cost_rate(self) -> float:
        try:
            return float(current_app.config.get("SIMULATOR_FUEL_COST_PER_KG_CO2", FUEL_COST_PER_KG_CO2))
        except Exception:
            return FUEL_COST_PER_KG_CO2

    def _current_payload(self, user_id: int) -> dict[str, float | int]:
        averages = self.model.get_user_averages(user_id)
        total_kg = float(averages["transport_kg"]) + float(averages["food_kg"]) + float(averages["electricity_kg"])
        return {
            "transport_kg": float(averages["transport_kg"]),
            "food_kg": float(averages["food_kg"]),
            "electricity_kg": float(averages["electricity_kg"]),
            "total_kg": round(total_kg, 4),
            "current_score": self._score_for_total(total_kg),
        }

    def get_current_averages(self, user_id: int) -> dict[str, float | int]:
        return self._current_payload(user_id)

    def _validate_int_range(self, name: str, value, minimum: int, maximum: int) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer between {minimum} and {maximum}.")
        if number < minimum or number > maximum:
            raise ValueError(f"{name} must be an integer between {minimum} and {maximum}.")
        return number

    def simulate(
        self,
        user_id: int,
        car_pct,
        diet_type,
        electricity_pct,
        transit_days,
    ) -> dict[str, object]:
        car_pct_value = self._validate_int_range("car_pct", car_pct, 0, 100)
        electricity_pct_value = self._validate_int_range("electricity_pct", electricity_pct, 0, 100)
        transit_days_value = self._validate_int_range("transit_days", transit_days, 0, 7)
        diet_type_value = str(diet_type or "").strip().lower()
        if diet_type_value not in self.VALID_DIETS:
            raise ValueError("diet_type must be one of: omnivore, vegetarian, vegan.")

        averages = self.model.get_user_averages(user_id)
        current_transport_kg = float(averages["transport_kg"])
        current_food_kg = float(averages["food_kg"])
        current_electricity_kg = float(averages["electricity_kg"])
        current_total_kg = current_transport_kg + current_food_kg + current_electricity_kg

        diet_multiplier = {
            "omnivore": 1.0,
            "vegetarian": 0.7,
            "vegan": 0.4,
        }[diet_type_value]

        projected_transport_kg = current_transport_kg * (1 - car_pct_value / 100.0) * (1 - transit_days_value / 7.0)
        projected_food_kg = current_food_kg * diet_multiplier
        projected_electricity_kg = current_electricity_kg * (1 - electricity_pct_value / 100.0)
        projected_total_kg = projected_transport_kg + projected_food_kg + projected_electricity_kg

        savings_kg = current_total_kg - projected_total_kg
        trees_saved = savings_kg / (21.0 / 365.0) if savings_kg else 0.0
        fuel_cost_saved = savings_kg * self._fuel_cost_rate()

        current_score = self._score_for_total(current_total_kg)
        projected_score = self._score_for_total(projected_total_kg)

        return {
            "current": {
                "transport_kg": round(current_transport_kg, 4),
                "food_kg": round(current_food_kg, 4),
                "electricity_kg": round(current_electricity_kg, 4),
                "total_kg": round(current_total_kg, 4),
                "score": current_score,
            },
            "projected": {
                "transport_kg": round(projected_transport_kg, 4),
                "food_kg": round(projected_food_kg, 4),
                "electricity_kg": round(projected_electricity_kg, 4),
                "total_kg": round(projected_total_kg, 4),
                "score": projected_score,
            },
            "savings": {
                "kg": round(savings_kg, 4),
                "trees_saved": round(trees_saved, 4),
                "fuel_cost_saved": round(fuel_cost_saved, 4),
            },
            "score_delta": int(projected_score - current_score),
            "inputs": {
                "car_pct": car_pct_value,
                "diet_type": diet_type_value,
                "electricity_pct": electricity_pct_value,
                "transit_days": transit_days_value,
            },
        }
