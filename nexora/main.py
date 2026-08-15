"""
nexora/main.py
--------------
CLI entry point for Nexora.

Usage:
    python -m nexora.main "Fix the failing authentication test"
    python -m nexora.main --task "Optimize the database query in users.py"
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import uuid

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.prompt import Confirm

load_dotenv()

console = Console()


def setup_logging() -> None:
    level = os.getenv("LOG_LEVEL", "WARNING").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # Suppress noisy third-party loggers
    for noisy in ("httpx", "httpx2", "httpcore", "openai", "langsmith"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _print_final(final_state: object) -> None:
    from nexora.agent.state import AgentState, AgentStatus

    if not isinstance(final_state, AgentState):
        return

    console.print(Rule("[bold green]Plan[/bold green]"))
    for step in final_state.plan:
        mark = "[green]✓[/green]" if step.done else "[yellow]○[/yellow]"
        console.print(f"  {mark} [{step.index + 1}] {step.description}")

    console.print(Rule("[bold green]Result[/bold green]"))
    if final_state.result:
        console.print(Panel(final_state.result, border_style="green"))
    else:
        console.print("[red]No result produced.[/red]")

    status_color = "green" if final_state.status == AgentStatus.COMPLETED else "red"
    console.print(
        f"\nStatus: [{status_color}]{final_state.status.value.upper()}[/{status_color}]"
    )

    if final_state.errors:
        console.print(Rule("[bold red]Errors[/bold red]"))
        for err in final_state.errors:
            console.print(f"  [red]• {err}[/red]")


def run(task: str, repo_path: str | None = None) -> None:
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command

    from nexora.agent.llm import build_llm
    from nexora.agent.runtime import build_graph
    from nexora.agent.state import AgentState, AgentStatus

    console.print(Rule("[bold blue]Nexora Agent[/bold blue]"))
    console.print(Panel(f"[bold]{task}[/bold]", title="Task", border_style="blue"))

    # --- Phase 3: set up Docker environment if --repo provided ---
    environment = None
    if repo_path:
        from nexora.environment import DockerEnvironment, Repository
        repo = Repository(repo_path)
        environment = DockerEnvironment(repo)
        console.print(f"[dim]Starting Docker sandbox for: {repo.mount_path}[/dim]")
        environment.start()
        console.print(f"[green]Sandbox ready.[/green] Container: {environment.container_name}\n")

    try:
        llm = build_llm()
        checkpointer = MemorySaver()
        graph = build_graph(llm, checkpointer=checkpointer, environment=environment)

        thread_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": thread_id}}
        initial_state = AgentState(task=task)

        console.print("\n[dim]Running agent...[/dim]\n")

        result = graph.invoke(initial_state, config=config)  # type: ignore[arg-type]

        while True:
            interrupts = result.get("__interrupt__", [])
            if not interrupts:
                break

            interrupt_data = interrupts[0].value
            console.print(Rule("[bold yellow]Approval Required[/bold yellow]"))
            console.print(Panel(
                interrupt_data.get("message", "Agent wants to write a file."),
                title="[yellow]Write File Request[/yellow]",
                border_style="yellow",
            ))

            approved = Confirm.ask("[bold]Approve this file write?[/bold]")
            decision = "yes" if approved else "no"

            if not approved:
                console.print("[red]Rejected. Agent will replan.[/red]\n")
            else:
                console.print("[green]Approved. Continuing...[/green]\n")

            result = graph.invoke(Command(resume=decision), config=config)

        final_state = AgentState.model_validate(result)
        _print_final(final_state)

    finally:
        if environment is not None:
            console.print("\n[dim]Stopping Docker sandbox...[/dim]")
            environment.stop()
            console.print("[green]Sandbox stopped.[/green]")


def main() -> None:
    setup_logging()

    parser = argparse.ArgumentParser(
        prog="nexora",
        description="Nexora autonomous agent",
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
    parser.add_argument(
        "--repo",
        dest="repo",
        default=None,
        help="Path to a local repository to mount in the Docker sandbox.",
    )

    args = parser.parse_args()
    task = args.task or args.task_flag

    if not task:
        parser.print_help()
        sys.exit(1)

    run(task, repo_path=args.repo)


if __name__ == "__main__":
    main()
