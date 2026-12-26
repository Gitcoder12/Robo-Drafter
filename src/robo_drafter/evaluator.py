from __future__ import annotations

import math
import random
from typing import Any


class Evaluator:
    """
    Extremely simple synthetic success evaluator.
    In real robotics you would plug in vision / force / state feedback here.
    For now we simulate outcomes so the adaptive loop can be exercised reproducibly.
    """

    def __init__(
        self,
        seed: int | None = None,
        rng: random.Random | None = None,
    ) -> None:
        if rng is not None:
            self._rng: random.Random | Any = rng
        elif seed is not None:
            self._rng = random.Random(seed)
        else:
            self._rng = random

    def evaluate(
        self,
        task_name: str,
        policy_params: dict[str, int | float],
        task_cfg: dict[str, Any],
    ) -> float:
        """Return a synthetic score between 0.0 and 1.0."""
        _ = (task_name, task_cfg)
        speed = float(policy_params.get("speed", 0.5))
        precision = float(policy_params.get("precision", 0.5))
        exploration = float(policy_params.get("exploration", 0.1))

        for name, value in (
            ("speed", speed),
            ("precision", precision),
            ("exploration", exploration),
        ):
            if not math.isfinite(value):
                raise ValueError(f"policy parameter {name!r} must be finite")
        if exploration < 0:
            raise ValueError("policy parameter 'exploration' must be non-negative")

        # Base success chance rises with precision and moderate speed
        base = 0.35 + (precision * 0.45) + (min(speed, 0.8) * 0.15)

        # Exploration adds variance
        noise = self._rng.uniform(-exploration, exploration)
        score = max(0.0, min(1.0, base + noise))

        # Tiny bias so repeated good policies improve over time
        if precision > 0.75 and speed > 0.5:
            score = min(1.0, score + 0.05)

        return round(score, 3)
