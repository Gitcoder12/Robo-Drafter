from __future__ import annotations

import random
import re
from typing import Any

from .policy import Policy

_VERSION_SUFFIX_RE = re.compile(r"(?:_(?:upgraded|mutated))?_v\d+$")


def _base_policy_name(name: str) -> str:
    """Strip repeated upgrade/mutation version suffixes so policy names stay bounded."""
    base = name.strip()
    while True:
        stripped = _VERSION_SUFFIX_RE.sub("", base)
        if not stripped or stripped == base:
            return base
        base = stripped


class Mutator:
    """Handles upgrade / mutate / replace decisions."""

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

    def upgrade(self, policy: Policy) -> Policy:
        """Strengthen the current policy (good run)."""
        new = policy.clone()
        new.version += 1
        new.name = f"{_base_policy_name(policy.name)}_upgraded_v{new.version}"

        # Increase precision and slightly increase speed
        new.params["precision"] = round(min(0.95, float(new.params.get("precision", 0.5)) + 0.07), 4)
        new.params["speed"] = round(min(0.9, float(new.params.get("speed", 0.5)) + 0.03), 4)
        new.params["exploration"] = round(
            max(0.05, float(new.params.get("exploration", 0.15)) - 0.02),
            4,
        )
        new.validate()
        return new

    def mutate(self, policy: Policy) -> Policy:
        """Small random changes (mediocre run)."""
        new = policy.clone()
        new.version += 1
        new.name = f"{_base_policy_name(policy.name)}_mutated_v{new.version}"

        tunable_keys = ("speed", "precision", "exploration")
        if not any(key in new.params for key in tunable_keys):
            new.params.update({"speed": 0.5, "precision": 0.5, "exploration": 0.15})

        for key in tunable_keys:
            if key in new.params:
                delta = self._rng.uniform(-0.12, 0.12)
                new.params[key] = round(max(0.05, min(0.95, float(new.params[key]) + delta)), 4)
        new.validate()
        return new

    def replace(self, policy: Policy) -> Policy:
        """Complete strategy replacement (failure)."""
        new = policy.clone()
        new.version += 1
        new.name = f"fresh_policy_v{new.version}"

        # Completely new parameter set
        new.params = {
            "speed": round(self._rng.uniform(0.3, 0.8), 2),
            "precision": round(self._rng.uniform(0.4, 0.85), 2),
            "retry_limit": self._rng.randint(1, 4),
            "exploration": round(self._rng.uniform(0.1, 0.3), 2),
        }
        new.validate()
        return new
