from pathlib import Path

from robo_drafter import AdaptiveAgent
from robo_drafter.config_loader import resolve_config_path

if __name__ == "__main__":
    config_path = resolve_config_path()
    output_path = Path(__file__).resolve().parents[1] / "config" / "learned_policy.yaml"
    agent = AdaptiveAgent(config_path)
    agent.run_workflow(["pick_and_place", "navigate", "pick_and_place"])
    agent.save_policy(output_path)
