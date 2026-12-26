from __future__ import annotations

import logging
import math

logger = logging.getLogger("RoboDrafter.Kinematics")


class RobotArm2DOF:
    """Calculates motor angles for a 2-joint robotic arm."""

    def __init__(self, link1_length: float, link2_length: float) -> None:
        if not math.isfinite(link1_length) or link1_length <= 0:
            raise ValueError("link1_length must be a finite positive number")
        if not math.isfinite(link2_length) or link2_length <= 0:
            raise ValueError("link2_length must be a finite positive number")
        self.L1 = float(link1_length)
        self.L2 = float(link2_length)

    def is_reachable(self, target_x: float, target_y: float) -> bool:
        """Return True if (target_x, target_y) lies within the arm's reachable annulus."""
        if not (math.isfinite(target_x) and math.isfinite(target_y)):
            return False
        dist = math.hypot(target_x, target_y)
        min_reach = abs(self.L1 - self.L2)
        max_reach = self.L1 + self.L2
        return min_reach - 1e-9 <= dist <= max_reach + 1e-9

    def forward_kinematics(self, theta1_deg: float, theta2_deg: float) -> tuple[float, float]:
        """Compute end-effector (x, y) from shoulder and elbow angles in degrees."""
        r1 = math.radians(theta1_deg)
        r2 = math.radians(theta2_deg)
        x = self.L1 * math.cos(r1) + self.L2 * math.cos(r1 + r2)
        y = self.L1 * math.sin(r1) + self.L2 * math.sin(r1 + r2)
        return x, y

    def calculate_angles(self, target_x: float, target_y: float) -> tuple[float, float]:
        """
        Returns (theta1, theta2) in degrees.
        Theta 1 is the shoulder, Theta 2 is the elbow.
        Returns (0.0, 0.0) and logs a warning if the target is unreachable.
        """
        if not (math.isfinite(target_x) and math.isfinite(target_y)):
            logger.warning("Target (%s, %s) is not finite.", target_x, target_y)
            return 0.0, 0.0

        dist_sq = target_x**2 + target_y**2
        dist = math.sqrt(dist_sq)
        min_reach = abs(self.L1 - self.L2)
        max_reach = self.L1 + self.L2

        # Check outer and inner workspace boundaries
        if dist > max_reach + 1e-9 or dist < min_reach - 1e-9:
            logger.warning("Target (%s, %s) is out of reach.", target_x, target_y)
            return 0.0, 0.0

        # Law of Cosines for Theta 2 (Elbow joint)
        cos_theta2 = (dist_sq - self.L1**2 - self.L2**2) / (2 * self.L1 * self.L2)
        cos_theta2 = max(-1.0, min(1.0, cos_theta2))  # Clamp to prevent math domain errors

        # We use the negative root for an "elbow up" configuration
        sin_theta2 = -math.sqrt(max(0.0, 1.0 - cos_theta2**2))
        theta2 = math.atan2(sin_theta2, cos_theta2)

        # Law of Sines for Theta 1 (Shoulder joint)
        theta1 = math.atan2(target_y, target_x) - math.atan2(
            self.L2 * sin_theta2,
            self.L1 + self.L2 * cos_theta2,
        )

        # Convert to degrees
        return math.degrees(theta1), math.degrees(theta2)
