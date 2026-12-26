"""
RoboDrafter - Square-Cube Law Solutions.
Solves the weight/strength problem of giant mechs using multi-legged designs,
aerial thrust, and advanced materials.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger("RoboDrafter.SquareCubeSolutions")


@dataclass(frozen=True)
class MaterialSpec:
    name: str
    density: float
    yield_strength_mpa: float

    def __getitem__(self, key: str) -> str | float:
        if key == "name":
            return self.name
        if key == "density":
            return self.density
        if key == "yield_strength_mpa":
            return self.yield_strength_mpa
        raise KeyError(key)


class Material(Enum):
    STEEL = MaterialSpec(name="Structural Steel", density=7850.0, yield_strength_mpa=250.0)
    ALUMINUM = MaterialSpec(name="Aircraft Aluminum", density=2810.0, yield_strength_mpa=500.0)
    TITANIUM = MaterialSpec(name="Titanium Alloy", density=4500.0, yield_strength_mpa=900.0)
    CARBON_FIBER = MaterialSpec(name="Carbon Fiber", density=1600.0, yield_strength_mpa=1500.0)
    GRAPHENE = MaterialSpec(
        name="Graphene Composite",
        density=1000.0,
        yield_strength_mpa=5000.0,
    )  # Sci-fi material


@dataclass
class MechaConfig:
    total_mass_kg: float
    height_m: float
    footprint_area_sqm: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.total_mass_kg) or self.total_mass_kg <= 0:
            raise ValueError("total_mass_kg must be a finite positive number")
        if not math.isfinite(self.height_m) or self.height_m <= 0:
            raise ValueError("height_m must be a finite positive number")
        if not math.isfinite(self.footprint_area_sqm) or self.footprint_area_sqm <= 0:
            raise ValueError("footprint_area_sqm must be a finite positive number")


class SquareCubeSolutions:
    GRAVITY = 9.81

    @classmethod
    def distribute_leg_load(cls, config: MechaConfig, num_legs: int) -> dict[str, float] | None:
        """
        Solution 1: Multi-Legged Design (Hexapod/Spider).
        Distributing weight across 6 or 8 legs drastically reduces the stress on each joint
        and allows for a lower center of gravity (no need for massive balancing algorithms like bipeds).
        """
        if num_legs < 2:
            return None

        weight_per_leg = (config.total_mass_kg * cls.GRAVITY) / num_legs
        logger.info("Legs: %d | Weight per leg: %.2f N", num_legs, weight_per_leg)

        # Calculate joint torque reduction compared to a 2-legged biped
        biped_load = (config.total_mass_kg * cls.GRAVITY) / 2
        reduction = (1.0 - (weight_per_leg / biped_load)) * 100.0
        logger.info("Joint stress reduction vs biped: %.1f%%", reduction)
        return {
            "num_legs": float(num_legs),
            "weight_per_leg_n": weight_per_leg,
            "reduction_pct": reduction,
        }

    @classmethod
    def calculate_aerial_lift(cls, config: MechaConfig, wing_area_sqm: float) -> dict[str, Any]:
        """
        Solution 2: Aerial Wings (Flight).
        To fly, thrust must exceed weight. We calculate the required thrust-to-weight ratio.
        For a 40-ton mech, traditional wings won't work. We need jet thrusters.
        """
        if not math.isfinite(wing_area_sqm) or wing_area_sqm < 0:
            raise ValueError("wing_area_sqm must be a finite non-negative number")

        weight_n = config.total_mass_kg * cls.GRAVITY

        # Rule of thumb: To hover, thrust = weight. To maneuver, thrust = 1.5x weight.
        required_thrust_n = weight_n * 1.5

        # If using jet engines (approx 150 N/kg of engine mass), calculate engine mass needed
        engine_mass_kg = required_thrust_n / 150.0
        feasible = engine_mass_kg <= config.total_mass_kg * 0.3

        logger.info("Total Weight: %.0f N", weight_n)
        logger.info("Required Thrust for maneuverability: %.0f N", required_thrust_n)
        logger.info("Estimated Jet Engine Mass required: %.0f kg", engine_mass_kg)

        if not feasible:
            logger.warning(
                "WARNING: Engines are too heavy (>30%% of total mass). "
                "The mech will not fly with current tech. Needs anti-gravity."
            )

        return {
            "weight_n": weight_n,
            "required_thrust_n": required_thrust_n,
            "engine_mass_kg": engine_mass_kg,
            "wing_area_sqm": wing_area_sqm,
            "feasible": feasible,
        }

    @classmethod
    def optimize_material(cls, volume_m3: float) -> list[dict[str, Any]]:
        """
        Solution 3: Lightweight Materials.
        We calculate the mass of the mech using different materials.
        """
        if not math.isfinite(volume_m3) or volume_m3 < 0:
            raise ValueError("volume_m3 must be a finite non-negative number")

        logger.info("--- Material Analysis ---")
        results: list[dict[str, Any]] = []
        for mat in Material:
            mass = volume_m3 * mat.value.density
            strength = mat.value.yield_strength_mpa
            logger.info(
                "%s: Mass = %.0f kg | Yield Strength = %.0f MPa",
                mat.value.name,
                mass,
                strength,
            )
            results.append(
                {
                    "material": mat.name,
                    "name": mat.value.name,
                    "mass_kg": mass,
                    "yield_strength_mpa": strength,
                }
            )
        return results


# --- RUNNING THE SOLUTIONS ---
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    # A giant 50m tall mech with a volume of roughly 1000 cubic meters (if it were solid)
    # But remember, we are using hollow trusses, so the actual material volume is much lower.
    mecha = MechaConfig(total_mass_kg=40000, height_m=18.0, footprint_area_sqm=100.0)

    logger.info("=== TESTING MULTI-LEGGED DESIGN ===")
    SquareCubeSolutions.distribute_leg_load(mecha, num_legs=2)  # Humanoid
    SquareCubeSolutions.distribute_leg_load(mecha, num_legs=6)  # Spider

    logger.info("=== TESTING AERIAL FLIGHT ===")
    SquareCubeSolutions.calculate_aerial_lift(mecha, wing_area_sqm=200.0)

    logger.info("=== TESTING ADVANCED MATERIALS ===")
    # Assuming the structural frame (trusses) has a volume of 50 cubic meters
    SquareCubeSolutions.optimize_material(volume_m3=50.0)
