"""
RoboDrafter - Power Distribution & Fuse Simulation.
Calculates electrical load, wire sizing, and implements safety fuses to prevent mech fires.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger("RoboDrafter.PowerSystem")


@dataclass(frozen=True)
class WireSpec:
    resistivity: float
    max_temp_c: float

    def __getitem__(self, key: str) -> float:
        if key == "resistivity":
            return self.resistivity
        if key == "max_temp_c":
            return self.max_temp_c
        raise KeyError(key)


class WireMaterial(Enum):
    COPPER = WireSpec(resistivity=1.68e-8, max_temp_c=150.0)
    ALUMINUM = WireSpec(resistivity=2.82e-8, max_temp_c=120.0)
    SUPERCONDUCTOR = WireSpec(resistivity=0.0, max_temp_c=300.0)  # Sci-fi


@dataclass
class Fuse:
    rating_amps: float
    trip_time_ms: float
    is_blown: bool = False
    accumulated_exposure_ms: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.rating_amps) or self.rating_amps <= 0:
            raise ValueError("rating_amps must be a finite positive number")
        if not math.isfinite(self.trip_time_ms) or self.trip_time_ms < 0:
            raise ValueError("trip_time_ms must be a finite non-negative number")

    def reset(self) -> None:
        """Reset fuse state after replacement."""
        self.is_blown = False
        self.accumulated_exposure_ms = 0.0

    def check_trip(self, current_amps: float, time_exposed_ms: float) -> bool:
        """
        Simulates a fast-acting fuse. Accumulates overload exposure across calls
        and blows once cumulative exposure at current > rating reaches trip_time_ms.
        """
        if not math.isfinite(current_amps) or current_amps < 0:
            raise ValueError("current_amps must be a finite non-negative number")
        if not math.isfinite(time_exposed_ms) or time_exposed_ms < 0:
            raise ValueError("time_exposed_ms must be a finite non-negative number")

        if self.is_blown:
            return True

        if current_amps > self.rating_amps:
            self.accumulated_exposure_ms += time_exposed_ms
            if self.accumulated_exposure_ms >= self.trip_time_ms:
                self.is_blown = True
                logger.critical(
                    "FUSE BLOWN! Current %.1fA exceeded rating %sA for %.1fms.",
                    current_amps,
                    self.rating_amps,
                    self.accumulated_exposure_ms,
                )
                return True
        else:
            self.accumulated_exposure_ms = 0.0

        return False


class PowerBus:
    def __init__(self, system_voltage_v: float) -> None:
        if not math.isfinite(system_voltage_v) or system_voltage_v <= 0:
            raise ValueError("system_voltage_v must be a finite positive number")
        self.voltage = float(system_voltage_v)
        self.max_system_amps = 0.0

    def calculate_current(self, power_draw_watts: float) -> float:
        """Ohm's Law: I = P / V."""
        if not math.isfinite(power_draw_watts) or power_draw_watts < 0:
            raise ValueError("power_draw_watts must be a finite non-negative number")
        current = power_draw_watts / self.voltage
        self.max_system_amps = max(self.max_system_amps, current)
        return current

    def calculate_wire_heat(
        self,
        current_amps: float,
        wire_length_m: float,
        cross_section_mm2: float,
        material: WireMaterial,
    ) -> dict[str, Any]:
        """
        Calculates Joule Heating (P = I^2 * R) to see if the wire will melt.
        """
        if not math.isfinite(current_amps) or current_amps < 0:
            raise ValueError("current_amps must be a finite non-negative number")
        if not math.isfinite(wire_length_m) or wire_length_m < 0:
            raise ValueError("wire_length_m must be a finite non-negative number")
        if not math.isfinite(cross_section_mm2) or cross_section_mm2 <= 0:
            raise ValueError("cross_section_mm2 must be a finite positive number")

        # Resistance R = rho * (L / A); convert mm2 to m2
        area_m2 = cross_section_mm2 * 1e-6
        resistance = material.value.resistivity * (wire_length_m / area_m2)

        # Power lost as heat (Watts)
        heat_watts = (current_amps**2) * resistance

        # Simplified temperature rise estimation (assumes no cooling)
        temp_rise = heat_watts * 0.05  # Arbitrary scaling for simulation
        estimated_temp = 25.0 + temp_rise  # Assuming 25C ambient

        status = "SAFE"
        if estimated_temp > material.value.max_temp_c:
            status = "MELTDOWN"
            logger.error(
                "WIRE MELTDOWN! Estimated temp %.1fC exceeds max %sC.",
                estimated_temp,
                material.value.max_temp_c,
            )

        return {
            "resistance_ohms": resistance,
            "heat_watts": heat_watts,
            "estimated_temp_c": estimated_temp,
            "status": status,
        }


# --- SIMULATION: ACTIVATING A GIANT MECH JOINT ---
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    # Standard EV voltage (800V). At 48V, the amps would be so high the wires would vaporize.
    mech_grid = PowerBus(system_voltage_v=800.0)

    # The Mech Knee Actuator requires 500 kW (500,000 Watts) to lift the leg.
    actuator_power_w = 500_000

    # Calculate Current Draw
    current = mech_grid.calculate_current(actuator_power_w)
    logger.info(
        "Actuator demands %sW at %sV. Current draw: %.1f Amps",
        actuator_power_w,
        mech_grid.voltage,
        current,
    )

    # We install a 700 Amp Fast-Acting Fuse
    knee_fuse = Fuse(rating_amps=700, trip_time_ms=5.0)

    # The mech steps in mud, the leg gets jammed, and the motor stalls.
    # Current spikes to 900 Amps.
    stall_current = 900.0
    logger.warning("LEG JAMMED! Motor stall detected. Current spiking to %sA!", stall_current)

    # We check the fuse after 2ms
    if not knee_fuse.check_trip(stall_current, time_exposed_ms=2.0):
        logger.info("Fuse held. Checking wire heat...")
        # Wire is 10mm2 Copper (Too thin for 900A!)
        heat_data = mech_grid.calculate_wire_heat(stall_current, 2.0, 10.0, WireMaterial.COPPER)
        logger.info("Heat data: %s", heat_data)

    # We check the fuse again after 4ms more (6ms total overload exposure)
    if knee_fuse.check_trip(stall_current, time_exposed_ms=4.0):
        logger.critical(
            "EMERGENCY POWER CUTOFF TRIGGERED. Mech is safe. Rewire with 100mm2 wire."
        )
