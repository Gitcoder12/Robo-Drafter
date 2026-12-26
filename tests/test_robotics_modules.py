"""Unit and regression tests for standalone robotics utility modules."""

from __future__ import annotations

import math

import pytest

from kinematics import RobotArm2DOF
from kinematics_tree import Joint, KinematicChain
from modular_robot import Module, PortSpec, RobotChassis
from power_system import Fuse, PowerBus, WireMaterial
from square_cube_solutions import Material, MechaConfig, SquareCubeSolutions


def test_robot_arm_2dof_reachable_and_inner_outer_dead_zones():
    arm = RobotArm2DOF(10.0, 3.0)

    assert arm.is_reachable(8.0, 0.0)
    assert arm.is_reachable(5.0, 5.0)
    assert not arm.is_reachable(14.0, 0.0)  # Beyond outer limit (13.0)
    assert not arm.is_reachable(2.0, 0.0)  # Inside inner dead zone (< 7.0)

    for tx, ty in [(8.0, 0.0), (5.0, 5.0), (0.0, 10.0), (13.0, 0.0)]:
        t1, t2 = arm.calculate_angles(tx, ty)
        fx, fy = arm.forward_kinematics(t1, t2)
        assert math.isclose(fx, tx, abs_tol=1e-6)
        assert math.isclose(fy, ty, abs_tol=1e-6)

    assert arm.calculate_angles(2.0, 0.0) == (0.0, 0.0)
    assert arm.calculate_angles(20.0, 0.0) == (0.0, 0.0)

    with pytest.raises(ValueError):
        RobotArm2DOF(0.0, 5.0)


def test_fabrik_converges_on_collinear_and_diagonal_interior_targets():
    chain = KinematicChain("arm", (0.0, 0.0), [Joint("shoulder", 5.0), Joint("elbow", 5.0)])

    for target in [(6.0, 0.0), (5.0, 5.0), (1.0, 0.0), (0.0, 0.0), (10.0, 0.0)]:
        pts = chain.solve_ik(target, tolerance=0.01, max_iterations=40)
        assert len(pts) == 3
        assert pts[0] == (0.0, 0.0)
        assert math.dist(pts[-1], target) <= 0.01
        assert math.isclose(math.dist(pts[0], pts[1]), 5.0, abs_tol=1e-6)
        assert math.isclose(math.dist(pts[1], pts[2]), 5.0, abs_tol=1e-6)

    # Outer unreachable target
    assert chain.solve_ik((11.0, 0.0)) == []

    # Inner unreachable target when one limb dominates
    asymmetric = KinematicChain("asym", (0.0, 0.0), [Joint("base", 10.0), Joint("tip", 2.0)])
    assert asymmetric.solve_ik((3.0, 0.0)) == []

    with pytest.raises(ValueError):
        chain.solve_ik((5.0, 0.0), max_iterations=0)
    with pytest.raises(ValueError):
        Joint("bad", -1.0)


def test_modular_robot_hotswap_power_and_cumulative_com_checks():
    chassis = RobotChassis(
        unit_id="Spot_Test",
        base_mass_kg=32.5,
        battery_capacity_wh=600.0,
        max_power_output_watts=300.0,
    )
    chassis.register_port(
        PortSpec("LEFT", max_payload_kg=10.0, max_voltage_v=48.0, max_current_amps=5.0, protocol="CAN", offset_x_meters=-0.5, offset_y_meters=0.0)
    )
    chassis.register_port(
        PortSpec("LEFT_REAR", max_payload_kg=10.0, max_voltage_v=48.0, max_current_amps=5.0, protocol="CAN", offset_x_meters=-0.5, offset_y_meters=0.0)
    )
    chassis.register_port(
        PortSpec("RIGHT", max_payload_kg=10.0, max_voltage_v=48.0, max_current_amps=5.0, protocol="CAN", offset_x_meters=0.5, offset_y_meters=0.0)
    )

    mod_a = Module("M1", "Sensor A", mass_kg=6.0, operating_voltage_v=48.0, max_draw_amps=4.0, required_protocol="CAN")  # 192W, 29.43 Nm
    mod_b = Module("M2", "Sensor B", mass_kg=6.0, operating_voltage_v=48.0, max_draw_amps=4.0, required_protocol="CAN")  # 192W

    assert chassis.attach_payload("LEFT", mod_a) is True

    # Hot-swapping LEFT with another 192W module must NOT double-count mod_a (192W <= 300W)
    assert chassis.attach_payload("LEFT", mod_b) is True
    assert chassis.attached_modules["LEFT"].module_id == "M2"

    # Second module on same left side pushes net lateral torque to ~58.9 Nm (> 50 Nm) -> rejected
    mod_c = Module("M3", "Left Aux", mass_kg=6.0, operating_voltage_v=48.0, max_draw_amps=1.0, required_protocol="CAN")
    assert chassis.attach_payload("LEFT_REAR", mod_c) is False

    # Attaching equal weight on opposite RIGHT port counterbalances net torque to 0 Nm -> passes
    mod_counter = Module("M4", "Right Counter", mass_kg=6.0, operating_voltage_v=48.0, max_draw_amps=1.0, required_protocol="CAN")
    assert chassis.attach_payload("RIGHT", mod_counter) is True

    assert chassis.detach_payload("LEFT") == mod_b
    assert chassis.detach_payload("LEFT") is None


def test_power_system_cumulative_fuse_and_wire_heating():
    bus = PowerBus(system_voltage_v=800.0)
    assert math.isclose(bus.calculate_current(500_000.0), 625.0)
    assert math.isclose(bus.max_system_amps, 625.0)

    thin_wire = bus.calculate_wire_heat(900.0, 2.0, 10.0, WireMaterial.COPPER)
    assert thin_wire["status"] == "MELTDOWN"

    thick_wire = bus.calculate_wire_heat(900.0, 2.0, 100.0, WireMaterial.COPPER)
    assert thick_wire["status"] == "SAFE"

    fuse = Fuse(rating_amps=700.0, trip_time_ms=5.0)
    assert fuse.check_trip(900.0, time_exposed_ms=2.0) is False
    # Safe current resets overload accumulator
    assert fuse.check_trip(500.0, time_exposed_ms=10.0) is False
    assert fuse.accumulated_exposure_ms == 0.0

    # Cumulative overload across calls: 2ms + 4ms = 6ms >= 5ms -> trips
    assert fuse.check_trip(900.0, time_exposed_ms=2.0) is False
    assert fuse.check_trip(900.0, time_exposed_ms=4.0) is True
    assert fuse.is_blown is True

    fuse.reset()
    assert fuse.is_blown is False

    with pytest.raises(ValueError):
        PowerBus(0.0)
    with pytest.raises(ValueError):
        bus.calculate_wire_heat(10.0, 1.0, 0.0, WireMaterial.COPPER)


def test_square_cube_solutions_returns_structured_metrics():
    mecha = MechaConfig(total_mass_kg=40_000.0, height_m=18.0, footprint_area_sqm=100.0)

    assert SquareCubeSolutions.distribute_leg_load(mecha, num_legs=1) is None
    hexapod = SquareCubeSolutions.distribute_leg_load(mecha, num_legs=6)
    assert hexapod is not None
    assert math.isclose(hexapod["reduction_pct"], 66.6666667, rel_tol=1e-5)

    flight = SquareCubeSolutions.calculate_aerial_lift(mecha, wing_area_sqm=200.0)
    assert flight["feasible"] is True
    assert flight["required_thrust_n"] > flight["weight_n"]

    materials = SquareCubeSolutions.optimize_material(volume_m3=50.0)
    assert len(materials) == len(Material)
    steel = next(m for m in materials if m["material"] == "STEEL")
    assert steel["mass_kg"] == 50.0 * Material.STEEL.value["density"]

    with pytest.raises(ValueError):
        MechaConfig(total_mass_kg=-1.0, height_m=10.0, footprint_area_sqm=10.0)
