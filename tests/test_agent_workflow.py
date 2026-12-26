"""End-to-end and deterministic unit tests for Evaluator, Mutator, AdaptiveAgent, and CLI."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console
from typer.testing import CliRunner

from robo_drafter import AdaptiveAgent, Evaluator, Mutator, Policy
from robo_drafter.cli import app

runner = CliRunner()


class FixedEvaluator(Evaluator):
    """Deterministic evaluator returning a scripted sequence of scores."""

    def __init__(self, scores: list[float]) -> None:
        super().__init__(seed=0)
        self._scores = iter(scores)

    def evaluate(
        self,
        task_name: str,
        policy_params: dict[str, int | float],
        task_cfg: dict[str, Any],
    ) -> float:
        _ = (task_name, policy_params, task_cfg)
        return next(self._scores)


class CorruptingMutator(Mutator):
    """Mutator that deliberately produces an out-of-range policy to test rollback safety."""

    def upgrade(self, policy: Policy) -> Policy:
        bad = policy.clone()
        bad.version += 1
        bad.params["speed"] = 5.0
        return bad


def test_evaluator_is_deterministic_with_seed_and_validates_inputs():
    ev1 = Evaluator(seed=42)
    ev2 = Evaluator(seed=42)
    params = {"speed": 0.6, "precision": 0.7, "exploration": 0.15}
    task = {"goal": "pick", "success_threshold": 0.75}

    scores1 = [ev1.evaluate("pick", params, task) for _ in range(5)]
    scores2 = [ev2.evaluate("pick", params, task) for _ in range(5)]

    assert scores1 == scores2
    assert all(0.0 <= s <= 1.0 for s in scores1)

    with pytest.raises(ValueError, match="must be finite"):
        ev1.evaluate("pick", {"speed": math.nan}, task)
    with pytest.raises(ValueError, match="non-negative"):
        ev1.evaluate("pick", {"exploration": -0.1}, task)


def test_mutator_upgrade_mutate_replace_keep_names_bounded_and_params_valid():
    policy = Policy.from_yaml("config/default.yaml")
    mutator = Mutator(seed=7)

    p = policy
    for _ in range(10):
        p = mutator.upgrade(p)
        p = mutator.mutate(p)

    assert p.version == 21
    assert p.name == "default_policy_mutated_v21"
    assert len(p.name) < 40
    assert 0.0 <= p.params["speed"] <= 1.0
    assert 0.0 <= p.params["precision"] <= 1.0
    assert 0.0 <= p.params["exploration"] <= 1.0

    replaced = mutator.replace(p)
    assert replaced.version == 22
    assert replaced.name == "fresh_policy_v22"
    assert isinstance(replaced.params["retry_limit"], int)
    assert 1 <= replaced.params["retry_limit"] <= 4
    replaced.validate()


def test_mutator_mutate_handles_empty_params():
    minimal = Policy(
        name="minimal",
        version=1,
        params={},
        tasks={"t": {"goal": "run", "success_threshold": 0.5}},
    )
    mutated = Mutator(seed=1).mutate(minimal)
    assert {"speed", "precision", "exploration"} <= set(mutated.params)
    mutated.validate()


def test_agent_decisions_for_upgrade_mutate_replace_and_high_threshold(tmp_path):
    cfg = tmp_path / "high_threshold.yaml"
    cfg.write_text(
        """\
name: strict_policy
version: 1
params:
  speed: 0.6
  precision: 0.7
  retry_limit: 2
  exploration: 0.15
tasks:
  standard:
    goal: standard task
    success_threshold: 0.75
  strict:
    goal: high precision task
    success_threshold: 0.90
""",
        encoding="utf-8",
    )

    # Sequence:
    # 1. standard @ 0.90 -> UPGRADE (>= 0.85 and >= 0.75)
    # 2. standard @ 0.78 -> MUTATE (>= 0.75 and < 0.85)
    # 3. standard @ 0.50 -> REPLACE (< 0.75)
    # 4. strict   @ 0.86 -> REPLACE (< 0.90 even though >= 0.85!)
    # 5. strict   @ 0.92 -> UPGRADE (>= 0.90 and >= 0.85)
    agent = AdaptiveAgent(
        cfg,
        evaluator=FixedEvaluator([0.90, 0.78, 0.50, 0.86, 0.92]),
        mutator=Mutator(seed=11),
        console_out=Console(quiet=True),
    )

    records = agent.run_workflow(["standard", "standard", "standard", "strict", "strict"])
    assert [r["decision"] for r in records] == [
        "UPGRADE",
        "MUTATE",
        "REPLACE",
        "REPLACE",
        "UPGRADE",
    ]
    assert [r["success"] for r in records] == [True, True, False, False, True]
    assert agent.policy.version == 6
    assert len(agent.policy_history) == 6


def test_agent_rolls_back_automatically_on_invalid_mutator_and_supports_manual_rollback():
    agent = AdaptiveAgent(
        "config/default.yaml",
        evaluator=FixedEvaluator([0.95]),
        mutator=CorruptingMutator(),
        console_out=Console(quiet=True),
    )
    original_dict = agent.policy.to_dict()

    agent.run_task("pick_and_place")
    assert agent.history[-1]["decision"] == "ROLLBACK"
    assert "between 0 and 1" in agent.history[-1]["rollback_reason"]
    assert agent.policy.to_dict() == original_dict
    assert len(agent.policy_history) == 1

    # Now verify manual rollback across valid transitions
    good_agent = AdaptiveAgent(
        "config/default.yaml",
        evaluator=FixedEvaluator([0.90, 0.76, 0.40]),
        mutator=Mutator(seed=3),
        console_out=Console(quiet=True),
    )
    v1 = good_agent.policy.clone()
    good_agent.run_task("pick_and_place")
    v2 = good_agent.policy.clone()
    good_agent.run_task("navigate")
    good_agent.run_task("multi")
    assert good_agent.policy.version == 4

    restored = good_agent.rollback(steps=2)
    assert restored.to_dict() == v2.to_dict()

    restored_initial = good_agent.rollback(steps=1)
    assert restored_initial.to_dict() == v1.to_dict()

    with pytest.raises(ValueError, match="Cannot roll back"):
        good_agent.rollback(steps=1)
    with pytest.raises(ValueError, match="positive integer"):
        good_agent.rollback(steps=0)


def test_agent_unknown_task_and_empty_workflow_raise_clear_errors():
    agent = AdaptiveAgent("config/default.yaml", seed=5, console_out=Console(quiet=True))

    with pytest.raises(ValueError, match="Unknown task 'unknown_task'.*pick_and_place"):
        agent.run_task("unknown_task")

    with pytest.raises(ValueError, match="at least one task"):
        agent.run_workflow([])


def test_agent_and_cli_work_outside_repository_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    agent = AdaptiveAgent(seed=123, console_out=Console(quiet=True))
    records = agent.run_workflow(["pick_and_place", "navigate"])
    assert len(records) == 2

    out_file = tmp_path / "evolved.yaml"
    result = runner.invoke(app, ["demo", "--seed", "123", "--output", str(out_file)])
    assert result.exit_code == 0, result.output
    assert out_file.exists()
    reloaded = Policy.from_yaml(out_file)
    assert reloaded.version == 5


def test_cli_commands_validate_run_workflow_and_error_exits(tmp_path):
    valid_res = runner.invoke(app, ["validate"])
    assert valid_res.exit_code == 0
    assert "default_policy" in valid_res.output
    assert "pick_and_place" in valid_res.output

    bad_cfg = tmp_path / "bad.yaml"
    bad_cfg.write_text("name: ''\nversion: 1\n", encoding="utf-8")
    invalid_res = runner.invoke(app, ["validate", str(bad_cfg)])
    assert invalid_res.exit_code == 1

    missing_res = runner.invoke(app, ["run", "pick_and_place", "-c", str(tmp_path / "nope.yaml")])
    assert missing_res.exit_code == 1

    unknown_task_res = runner.invoke(app, ["run", "does_not_exist", "--no-save"])
    assert unknown_task_res.exit_code == 1

    out_path = tmp_path / "single.yaml"
    run_res = runner.invoke(app, ["run", "pick_and_place", "--seed", "9", "-o", str(out_path)])
    assert run_res.exit_code == 0
    assert Path(out_path).exists()

    no_save_path = tmp_path / "should_not_exist.yaml"
    wf_res = runner.invoke(
        app,
        [
            "workflow",
            "pick_and_place,navigate,multi",
            "--seed",
            "9",
            "-o",
            str(no_save_path),
            "--no-save",
        ],
    )
    assert wf_res.exit_code == 0
    assert not no_save_path.exists()

    empty_wf_res = runner.invoke(app, ["workflow", " , , ", "--no-save"])
    assert empty_wf_res.exit_code == 1
