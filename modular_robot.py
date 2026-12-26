"""
RoboDrafter - Realistic Modular Robotics Payload System.
Models the physical and electrical constraints of industrial modular robots
(e.g., Boston Dynamics Spot, Universal Robots UR10, NASA Robonaut).

Implements:
- Quick-change mechanical ports.
- Power distribution limits (Voltage / Current).
- Communication bus validation (CAN bus, EtherCAT).
- Center of Mass (CoM) tipping prevention.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

logger = logging.getLogger("RoboDrafter.ModularRobot")


@dataclass
class PortSpec:
    """Represents a physical mounting point with electrical and data limits."""
    port_id: str
    max_payload_kg: float
    max_voltage_v: float
    max_current_amps: float
    protocol: str  # e.g., "CAN", "EtherCAT", "RS-485"
    offset_x_meters: float  # Distance from robot center (lateral)
    offset_y_meters: float  # Distance from robot center (longitudinal)


@dataclass
class Module:
    """A swappable payload (Arm, LiDAR, Gripper, Drill)."""
    module_id: str
    name: str
    mass_kg: float
    operating_voltage_v: float
    max_draw_amps: float
    required_protocol: str

    def calculate_power_watts(self) -> float:
        return self.operating_voltage_v * self.max_draw_amps


@dataclass
class RobotChassis:
    """The base mobile robot or robotic arm."""
    unit_id: str
    base_mass_kg: float
    battery_capacity_wh: float
    max_power_output_watts: float
    ports: dict[str, PortSpec] = field(default_factory=dict)
    attached_modules: dict[str, Module] = field(default_factory=dict)

    def register_port(self, port: PortSpec) -> None:
        self.ports[port.port_id] = port
        logger.info(
            "[%s] Port registered: %s (%s, %sV, max %skg)",
            self.unit_id,
            port.port_id,
            port.protocol,
            port.max_voltage_v,
            port.max_payload_kg,
        )

    def attach_payload(self, port_id: str, module: Module) -> bool:
        """Validates and hot-swaps a payload onto the robot."""
        logger.info("[%s] Attempting to attach %s to %s...", self.unit_id, module.name, port_id)

        if port_id not in self.ports:
            logger.error("[%s] REJECTED: Port %s does not exist.", self.unit_id, port_id)
            return False

        port = self.ports[port_id]

        # 1. Mechanical Payload Limit
        if module.mass_kg > port.max_payload_kg:
            logger.error(
                "[%s] REJECTED: %s (%skg) exceeds port payload limit (%skg).",
                self.unit_id,
                module.name,
                module.mass_kg,
                port.max_payload_kg,
            )
            return False

        # 2. Protocol Compatibility (CAN bus vs EtherCAT)
        if port.protocol != module.required_protocol:
            logger.error(
                "[%s] REJECTED: Protocol mismatch. Port is %s, module requires %s.",
                self.unit_id,
                port.protocol,
                module.required_protocol,
            )
            return False

        # 3. Electrical Compatibility (Voltage)
        if module.operating_voltage_v != port.max_voltage_v:
            logger.error(
                "[%s] REJECTED: Voltage mismatch. Port provides %sV, module requires %sV.",
                self.unit_id,
                port.max_voltage_v,
                module.operating_voltage_v,
            )
            return False

        # 4. Current Draw Limit
        if module.max_draw_amps > port.max_current_amps:
            logger.error(
                "[%s] REJECTED: %s draws %sA, exceeding port limit of %sA.",
                self.unit_id,
                module.name,
                module.max_draw_amps,
                port.max_current_amps,
            )
            return False

        # 5. Total Power Budget Check (exclude existing payload being replaced on this port)
        other_power_draw = sum(
            m.calculate_power_watts()
            for pid, m in self.attached_modules.items()
            if pid != port_id
        )
        new_total_power = other_power_draw + module.calculate_power_watts()

        if new_total_power > self.max_power_output_watts:
            logger.error(
                "[%s] REJECTED: Power budget exceeded! (%sW > %sW).",
                self.unit_id,
                new_total_power,
                self.max_power_output_watts,
            )
            return False

        # 6. Center of Mass (CoM) Tipping Check across all attached payloads
        if not self._check_center_of_mass(port, module):
            return False

        # All checks passed, engage mechanical locks
        self.attached_modules[port_id] = module
        logger.info(
            "[%s] SUCCESS: Payload %s locked to %s. Power draw: %sW.",
            self.unit_id,
            module.name,
            port_id,
            new_total_power,
        )
        return True

    def _check_center_of_mass(self, port: PortSpec, module: Module) -> bool:
        """
        Calculates if the robot will tip over due to net asymmetric weight across all ports.
        Uses a simplified net torque calculation: sum(mass * g * offset).
        """
        candidate_modules = {**self.attached_modules, port.port_id: module}
        net_torque_x = 0.0
        net_torque_y = 0.0
        for pid, mod in candidate_modules.items():
            p = self.ports[pid]
            net_torque_x += mod.mass_kg * 9.81 * p.offset_x_meters
            net_torque_y += mod.mass_kg * 9.81 * p.offset_y_meters

        net_torque_nm = math.hypot(net_torque_x, net_torque_y)

        # Simplified rule of thumb: if net tipping torque exceeds 50 Nm, chassis is unstable
        max_safe_torque_nm = 50.0

        if net_torque_nm > max_safe_torque_nm:
            logger.critical(
                "[%s] TIPPING HAZARD! Attaching %s at (X=%sm, Y=%sm) yields %.1f Nm net torque. Max safe: %s Nm.",
                self.unit_id,
                module.name,
                port.offset_x_meters,
                port.offset_y_meters,
                net_torque_nm,
                max_safe_torque_nm,
            )
            return False

        logger.info("[%s] CoM Check Passed. Net torque: %.1f Nm.", self.unit_id, net_torque_nm)
        return True

    def detach_payload(self, port_id: str) -> Module | None:
        """Safely releases a payload."""
        if port_id in self.attached_modules:
            module = self.attached_modules.pop(port_id)
            logger.warning(
                "[%s] Payload %s released from %s. Rebalancing chassis.",
                self.unit_id,
                module.name,
                port_id,
            )
            return module
        return None


# --- REAL-WORLD SIMULATION: BOSTON DYNAMICS SPOT ---
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    logger.info("=== INITIALIZING REAL-WORLD MODULAR ROBOT (SPOT-LIKE) ===")

    # 1. Create the Quadruped Base
    spot = RobotChassis(
        unit_id="Spot_Enterprise",
        base_mass_kg=32.5,
        battery_capacity_wh=600,
        max_power_output_watts=700,
    )

    # 2. Define physical mounting ports
    spot.register_port(
        PortSpec(
            port_id="TOP_RAIL",
            max_payload_kg=14.0,
            max_voltage_v=48.0,
            max_current_amps=10.0,
            protocol="CAN",
            offset_x_meters=0.0,
            offset_y_meters=0.0,
        )
    )

    # Define an arm port (like the Spot Arm)
    spot.register_port(
        PortSpec(
            port_id="FRONT_ARM_PORT",
            max_payload_kg=10.0,
            max_voltage_v=48.0,
            max_current_amps=15.0,
            protocol="EtherCAT",
            offset_x_meters=0.0,
            offset_y_meters=0.5,
        )
    )

    # 3. Create real-world payloads
    lidar_scanner = Module(
        module_id="LIDAR-01",
        name="Velodyne LiDAR",
        mass_kg=2.0,
        operating_voltage_v=48.0,
        max_draw_amps=1.5,
        required_protocol="CAN",
    )

    spot_arm = Module(
        module_id="ARM-01",
        name="Spot Arm",
        mass_kg=8.0,
        operating_voltage_v=48.0,
        max_draw_amps=12.0,
        required_protocol="EtherCAT",
    )

    heavy_drill = Module(
        module_id="DRILL-01",
        name="Concrete Drill",
        mass_kg=15.0,  # Over 14kg payload limit!
        operating_voltage_v=48.0,
        max_draw_amps=10.0,
        required_protocol="CAN",
    )

    # 4. Test the attachment logic
    # Test 1: Attach LiDAR to top rail (Should Pass)
    spot.attach_payload("TOP_RAIL", lidar_scanner)

    # Test 2: Attach Spot Arm to front port (Should Pass)
    spot.attach_payload("FRONT_ARM_PORT", spot_arm)

    # Test 3: Attach Concrete Drill to top rail (Should FAIL - too heavy)
    spot.attach_payload("TOP_RAIL", heavy_drill)
