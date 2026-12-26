from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config_loader import resolve_config_path
from .evaluator import Evaluator
from .mutator import Mutator
from .policy import Policy

console = Console()


class AdaptiveAgent:
    def __init__(
        self,
        config_path: str | Path | None = None,
        *,
        evaluator: Evaluator | None = None,
        mutator: Mutator | None = None,
        seed: int | None = None,
        upgrade_threshold: float = 0.85,
        console_out: Console | None = None,
    ) -> None:
        if (
            isinstance(upgrade_threshold, bool)
            or not isinstance(upgrade_threshold, (int, float))
            or not math.isfinite(upgrade_threshold)
            or not 0.0 <= upgrade_threshold <= 1.0
        ):
            raise ValueError("upgrade_threshold must be a finite number between 0 and 1")

        resolved_path = resolve_config_path(config_path)
        self.policy = Policy.from_yaml(resolved_path)
        self.upgrade_threshold = float(upgrade_threshold)

        shared_rng = random.Random(seed) if seed is not None else None
        self.evaluator = evaluator if evaluator is not None else Evaluator(rng=shared_rng)
        self.mutator = mutator if mutator is not None else Mutator(rng=shared_rng)
        self._console = console_out if console_out is not None else console

        self.history: list[dict[str, Any]] = []
        self.policy_history: list[Policy] = [self.policy.clone()]

    def run_task(self, task_name: str) -> float:
        if task_name not in self.policy.tasks:
            available = ", ".join(sorted(self.policy.tasks)) or "none configured"
            raise ValueError(f"Unknown task {task_name!r}. Available tasks: {available}")

        task_cfg = self.policy.tasks[task_name]
        threshold = float(task_cfg.get("success_threshold", 0.7))

        self._console.print(
            Panel(
                f"Executing task: [bold]{task_name}[/bold]\nGoal: {task_cfg.get('goal', '')}",
                title="Robo-Drafter",
            )
        )

        previous_policy = self.policy.clone()
        score = self.evaluator.evaluate(task_name, self.policy.params, task_cfg)
        success = score >= threshold

        # A failed run (score < threshold) must never trigger an upgrade, even when
        # a task's success_threshold exceeds upgrade_threshold.
        effective_upgrade_threshold = max(self.upgrade_threshold, threshold)
        if not success:
            decision = "REPLACE"
            candidate = self.mutator.replace(self.policy)
        elif score >= effective_upgrade_threshold:
            decision = "UPGRADE"
            candidate = self.mutator.upgrade(self.policy)
        else:
            decision = "MUTATE"
            candidate = self.mutator.mutate(self.policy)

        rollback_reason: str | None = None
        try:
            candidate.validate()
        except ValueError as exc:
            decision = "ROLLBACK"
            rollback_reason = str(exc)
            self.policy = previous_policy
            self._console.print(
                f"[yellow]Candidate policy rejected ({rollback_reason}); "
                f"rolled back to {self.policy.name} (v{self.policy.version}).[/yellow]"
            )
        else:
            self.policy = candidate
            self.policy_history.append(self.policy.clone())

        record: dict[str, Any] = {
            "task": task_name,
            "score": score,
            "threshold": threshold,
            "success": success,
            "decision": decision,
            "previous_version": previous_policy.version,
            "policy_version": self.policy.version,
            "policy_name": self.policy.name,
            "params": self.policy.params.copy(),
        }
        if rollback_reason is not None:
            record["rollback_reason"] = rollback_reason
        self.history.append(record)

        # Pretty output
        color = "green" if success else "red"
        self._console.print(f"Score: [{color}]{score:.3f}[/{color}]  (threshold {threshold})")
        self._console.print(
            f"Decision: [bold]{decision}[/bold] -> policy "
            f"[cyan]{self.policy.name}[/cyan] (v{self.policy.version})"
        )
        self._console.print(f"Params: {self.policy.params}")
        self._console.print()

        return score

    def rollback(self, steps: int = 1) -> Policy:
        """Roll back to a previous validated policy snapshot."""
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
            raise ValueError("rollback steps must be a positive integer")
        if steps >= len(self.policy_history):
            raise ValueError(
                f"Cannot roll back {steps} step(s); only {len(self.policy_history) - 1} "
                "prior policy snapshot(s) available"
            )

        del self.policy_history[-steps:]
        self.policy = self.policy_history[-1].clone()
        return self.policy

    def run_workflow(self, tasks: list[str]) -> list[dict[str, Any]]:
        if not tasks:
            raise ValueError("Workflow requires at least one task")

        self._console.print("[bold]Starting multi-task workflow[/bold]\n")
        start_index = len(self.history)
        for task_name in tasks:
            self.run_task(task_name)

        self._print_summary()
        return self.history[start_index:]

    def _print_summary(self) -> None:
        if not self.history:
            return

        table = Table(title="Run History")
        table.add_column("Task")
        table.add_column("Score")
        table.add_column("Decision")
        table.add_column("Policy")

        for h in self.history:
            table.add_row(
                h["task"],
                f"{h['score']:.3f}",
                h["decision"],
                f"{h['policy_name']} (v{h['policy_version']})",
            )
        self._console.print(table)

    def save_policy(self, path: str | Path = "config/current_policy.yaml") -> Path:
        output_path = Path(path)
        self.policy.save(output_path)
        self._console.print(f"[green]Policy saved -> {output_path}[/green]")
        return output_path
