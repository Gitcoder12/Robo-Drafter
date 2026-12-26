"""
RoboDrafter - Universal Kinematic Chain Solver.
Uses the FABRIK algorithm to solve Inverse Kinematics for ANY number of joints.
Works for a 2-link arm, a humanoid leg, or a giant mecha.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

logger = logging.getLogger("RoboDrafter.Kinematics")


@dataclass
class Joint:
    """Represents a physical joint (servo/motor)."""

    name: str
    length_to_next: float  # The length of the limb this joint controls

    def __post_init__(self) -> None:
        if not math.isfinite(self.length_to_next) or self.length_to_next <= 0:
            raise ValueError(f"Joint {self.name!r} length_to_next must be a finite positive number")


@dataclass
class KinematicChain:
    """A chain of joints (e.g., Shoulder -> Elbow -> Wrist)."""

    name: str
    origin: tuple[float, float]
    joints: list[Joint]

    def solve_ik(
        self,
        target: tuple[float, float],
        tolerance: float = 0.1,
        max_iterations: int = 10,
    ) -> list[tuple[float, float]]:
        """
        FABRIK Algorithm: Forward And Backward Reaching Inverse Kinematics.
        Returns a list of (x, y) coordinates representing the positions of each joint.
        """
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("tolerance must be a non-negative finite number")
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
            raise ValueError("max_iterations must be a positive integer")
        if not (math.isfinite(target[0]) and math.isfinite(target[1])):
            raise ValueError("target coordinates must be finite")

        logger.info("Solving IK for %s to target %s", self.name, target)

        num_joints = len(self.joints)
        if num_joints == 0:
            return [self.origin] if math.dist(self.origin, target) <= tolerance else []

        total_length = sum(j.length_to_next for j in self.joints)
        max_link = max(j.length_to_next for j in self.joints)
        min_reach = max(0.0, 2.0 * max_link - total_length)

        # 1. Check if target is reachable (outer and inner bounds)
        dist_to_target = math.dist(self.origin, target)
        if dist_to_target > total_length + 1e-9 or dist_to_target < min_reach - 1e-9:
            logger.error(
                "Target out of reach! Reach range: [%.2f, %.2f], Distance: %.2f",
                min_reach,
                total_length,
                dist_to_target,
            )
            return []

        # 2. Initialize joint positions from origin.
        # For interior targets on multi-joint chains, introduce a slight bend so
        # FABRIK does not get trapped on the collinear origin->target axis.
        base_angle = (
            math.atan2(target[1] - self.origin[1], target[0] - self.origin[0])
            if dist_to_target > 1e-12
            else 0.0
        )
        if num_joints >= 2 and dist_to_target < total_length - 1e-9:
            ratio = max(-1.0, min(1.0, dist_to_target / total_length))
            bend_offset = math.acos(ratio)
        else:
            bend_offset = 0.0

        positions: list[tuple[float, float]] = [self.origin]
        current_pos = self.origin
        for idx, joint in enumerate(self.joints):
            angle = base_angle + (bend_offset if idx % 2 == 0 else -bend_offset)
            next_x = current_pos[0] + joint.length_to_next * math.cos(angle)
            next_y = current_pos[1] + joint.length_to_next * math.sin(angle)
            current_pos = (next_x, next_y)
            positions.append(current_pos)

        # 3. Iterative FABRIK Loop
        iterations_run = 0
        for iteration in range(max_iterations):
            iterations_run = iteration + 1
            if math.dist(positions[-1], target) <= tolerance:
                break

            # --- STAGE 1: BACKWARD REACHING (Pull end effector to target) ---
            positions[-1] = target
            for i in range(num_joints - 1, -1, -1):
                length = self.joints[i].length_to_next
                dx = positions[i][0] - positions[i + 1][0]
                dy = positions[i][1] - positions[i + 1][1]
                dist = math.hypot(dx, dy)

                if dist < 1e-12:
                    # Overlapping joints: step along an orthogonal unit vector
                    ux, uy = -math.sin(base_angle), math.cos(base_angle)
                    positions[i] = (
                        positions[i + 1][0] + ux * length,
                        positions[i + 1][1] + uy * length,
                    )
                else:
                    ratio = length / dist
                    positions[i] = (
                        positions[i + 1][0] + dx * ratio,
                        positions[i + 1][1] + dy * ratio,
                    )

            # --- STAGE 2: FORWARD REACHING (Pull base back to origin) ---
            positions[0] = self.origin
            for i in range(num_joints):
                length = self.joints[i].length_to_next
                dx = positions[i + 1][0] - positions[i][0]
                dy = positions[i + 1][1] - positions[i][1]
                dist = math.hypot(dx, dy)

                if dist < 1e-12:
                    ux, uy = math.cos(base_angle), math.sin(base_angle)
                    positions[i + 1] = (
                        positions[i][0] + ux * length,
                        positions[i][1] + uy * length,
                    )
                else:
                    ratio = length / dist
                    positions[i + 1] = (
                        positions[i][0] + dx * ratio,
                        positions[i][1] + dy * ratio,
                    )

        logger.info("IK solved in %d iterations.", iterations_run)
        return positions
