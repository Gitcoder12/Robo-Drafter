"""Configuration loading and validation for Robo-Drafter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from robo_drafter.types import PolicyConfig

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "default.yaml"
_DEFAULT_RELATIVE_CONFIG = Path("config/default.yaml")


def resolve_config_path(path: str | Path | None = None) -> Path:
    """Resolve a policy config path, falling back to the repository default when appropriate."""
    if path is None:
        if _DEFAULT_RELATIVE_CONFIG.exists():
            return _DEFAULT_RELATIVE_CONFIG
        return DEFAULT_CONFIG_PATH

    candidate = Path(path)
    if candidate.exists():
        return candidate

    if candidate == _DEFAULT_RELATIVE_CONFIG and DEFAULT_CONFIG_PATH.exists():
        return DEFAULT_CONFIG_PATH

    return candidate


def load_yaml(path: str | Path) -> dict[str, Any]:
    """Load a YAML file and return its contents as a dictionary."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in {config_path}: {exc}") from exc

    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping, got {type(data)}")
    return data


def load_policy_config(path: str | Path | None = None) -> PolicyConfig:
    """Load configuration and convert it into a PolicyConfig object."""
    config_path = resolve_config_path(path)
    raw = load_yaml(config_path)

    name = raw.get("name", "default")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Config 'name' must be a non-empty string")

    strategy = raw.get("strategy", "baseline")
    if not isinstance(strategy, str) or not strategy.strip():
        raise ValueError("Config 'strategy' must be a non-empty string")

    params = raw.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Config 'params' must be a mapping")

    version = raw.get("version", "1.0")
    if version is None or isinstance(version, bool) or not isinstance(version, (str, int, float)):
        raise ValueError("Config 'version' must be a string or number")

    return PolicyConfig(
        name=name.strip(),
        version=str(version),
        params=params,
        strategy=strategy.strip(),
    )


def save_policy_config(config: PolicyConfig, path: str | Path) -> None:
    """Save a PolicyConfig back to a YAML file."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "name": config.name,
        "version": config.version,
        "strategy": config.strategy,
        "params": config.params,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)


def get_param(config: PolicyConfig, key: str, default: Any = None) -> Any:
    """Return a policy parameter, or the supplied default when it is absent."""
    return config.params.get(key, default)

