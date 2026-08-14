"""
nexora/main.py
--------------
CLI entry point for Nexora Phase 1.

Usage:
    python -m nexora.main "Fix the failing authentication test"
    python -m nexora.main --task "Optimize the database query in users.py"
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.text import Text

load_dotenv()

console = Console()


def setup_logging() -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def run(task: str) -> None:
    from nexora.agent.llm import build_llm
    from nexora.agent.runtime import build_graph
    from nexora.agent.state import AgentState, AgentStatus

    console.print(Rule("[bold blue]Nexora Agent — Phase 1[/bold blue]"))
    console.print(Panel(f"[bold]{task}[/bold]", title="Task", border_style="blue"))

    llm = build_llm()
    graph = build_graph(llm)

    initial_state = AgentState(task=task)

    console.print("\n[dim]Running agent...[/dim]\n")

    # LangGraph returns a plain dict — deserialise back into AgentState
    raw = graph.invoke(initial_state)  # type: ignore[arg-type]
    final_state = AgentState.model_validate(raw)

    # ---- Print plan ----
    console.print(Rule("[bold green]Plan[/bold green]"))
    for step in final_state.plan:
        mark = "[green]✓[/green]" if step.done else "[yellow]○[/yellow]"
        console.print(f"  {mark} [{step.index + 1}] {step.description}")

    # ---- Print result ----
    console.print(Rule("[bold green]Result[/bold green]"))
    if final_state.result:
        console.print(Panel(final_state.result, border_style="green"))
    else:
        console.print("[red]No result produced.[/red]")

    # ---- Status ----
    status_color = "green" if final_state.status == AgentStatus.COMPLETED else "red"
    console.print(
        f"\nStatus: [{status_color}]{final_state.status.value.upper()}[/{status_color}]"
    )

    if final_state.errors:
        console.print(Rule("[bold red]Errors[/bold red]"))
        for err in final_state.errors:
            console.print(f"  [red]• {err}[/red]")


def main() -> None:
    setup_logging()

    parser = argparse.ArgumentParser(
        prog="nexora",
        description="Nexora autonomous agent — Phase 1",
    )
    parser.add_argument(
        "task",
        nargs="?",
        help="Task description (positional)",
    )
    parser.add_argument(
        "--task",
        dest="task_flag",
        help="Task description (flag form)",
    )

    args = parser.parse_args()
    task = args.task or args.task_flag

    if not task:
        parser.print_help()
        sys.exit(1)

    run(task)


if __name__ == "__main__":
    main()
