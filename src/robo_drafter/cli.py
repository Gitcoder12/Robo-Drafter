from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from .agent import AdaptiveAgent
from .config_loader import resolve_config_path
from .policy import Policy

app = typer.Typer(help="Robo-Drafter - Adaptive robotic policy prototype")
_err_console = Console(stderr=True)
_out_console = Console()
_DEFAULT_OUTPUT_PATH = Path("config/current_policy.yaml")


def _load_agent(config: str | None, seed: int | None) -> AdaptiveAgent:
    try:
        return AdaptiveAgent(config, seed=seed)
    except (FileNotFoundError, ValueError) as exc:
        _err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc


@app.command()
def run(
    task: Annotated[
        str,
        typer.Argument(help="Task name defined in the policy config"),
    ] = "pick_and_place",
    config: Annotated[
        str | None,
        typer.Option("--config", "-c", help="Path to policy YAML (defaults to config/default.yaml)"),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to save the updated policy YAML"),
    ] = _DEFAULT_OUTPUT_PATH,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Optional random seed for reproducible evaluation and mutation"),
    ] = None,
    no_save: Annotated[
        bool,
        typer.Option("--no-save", help="Run without writing the evolved policy to disk"),
    ] = False,
) -> None:
    """Run a single task."""
    agent = _load_agent(config, seed)
    try:
        agent.run_task(task)
    except ValueError as exc:
        _err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if not no_save:
        agent.save_policy(output)


@app.command()
def workflow(
    tasks: Annotated[
        str,
        typer.Argument(help="Comma-separated list of task names"),
    ] = "pick_and_place,navigate",
    config: Annotated[
        str | None,
        typer.Option("--config", "-c", help="Path to policy YAML (defaults to config/default.yaml)"),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to save the updated policy YAML"),
    ] = _DEFAULT_OUTPUT_PATH,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Optional random seed for reproducible evaluation and mutation"),
    ] = None,
    no_save: Annotated[
        bool,
        typer.Option("--no-save", help="Run without writing the evolved policy to disk"),
    ] = False,
) -> None:
    """Run a multi-task workflow."""
    task_list = [t.strip() for t in tasks.split(",") if t.strip()]
    if not task_list:
        _err_console.print("[red]Error:[/red] Provide at least one task name.")
        raise typer.Exit(code=1)

    agent = _load_agent(config, seed)
    try:
        agent.run_workflow(task_list)
    except ValueError as exc:
        _err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if not no_save:
        agent.save_policy(output)


@app.command()
def demo(
    config: Annotated[
        str | None,
        typer.Option("--config", "-c", help="Path to policy YAML (defaults to config/default.yaml)"),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to save the updated policy YAML"),
    ] = _DEFAULT_OUTPUT_PATH,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Optional random seed for reproducible runs"),
    ] = None,
    no_save: Annotated[
        bool,
        typer.Option("--no-save", help="Run without writing the evolved policy to disk"),
    ] = False,
) -> None:
    """Run a quick multi-task demo of adaptive behavior."""
    agent = _load_agent(config, seed)
    demo_tasks = ["pick_and_place", "navigate", "pick_and_place", "multi"]
    try:
        agent.run_workflow(demo_tasks)
    except ValueError as exc:
        _err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if not no_save:
        agent.save_policy(output)


@app.command()
def validate(
    config: str | None = typer.Argument(
        None,
        help="Path to policy YAML to validate (defaults to config/default.yaml)",
    ),
) -> None:
    """Validate a policy YAML file and display its parameters and tasks."""
    resolved = resolve_config_path(config)
    try:
        policy = Policy.from_yaml(resolved)
    except (FileNotFoundError, ValueError) as exc:
        _err_console.print(f"[red]Invalid policy:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _out_console.print(
        f"[green]Valid policy[/green]: [bold]{policy.name}[/bold] "
        f"(v{policy.version}) from {resolved}"
    )
    _out_console.print(f"Params: {policy.params}")

    if policy.tasks:
        table = Table(title="Configured Tasks")
        table.add_column("Task")
        table.add_column("Threshold")
        table.add_column("Goal")
        for task_name, task_cfg in policy.tasks.items():
            table.add_row(
                task_name,
                f"{task_cfg['success_threshold']:.2f}",
                str(task_cfg["goal"]),
            )
        _out_console.print(table)


if __name__ == "__main__":
    app()
