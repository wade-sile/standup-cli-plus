"""CLI entry point for standup-cli."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel

from . import __version__
from .generator import generate_markdown, generate_plain, generate_weekly, generate_weekly_markdown
from .scanner import scan_all

console = Console()


@click.command()
@click.version_option(__version__, "-V", "--version")
@click.option(
    "-d", "--dir", "root_dir",
    default=".",
    help="Root directory to scan for git repos (default: current directory).",
    type=click.Path(exists=True, file_okay=False),
)
@click.option(
    "-w", "--since",
    default=None,
    help="Hours to look back (default: 24, or 168 with --weekly).",
    type=int,
)
@click.option(
    "--depth",
    default=3,
    help="Max directory depth for repo discovery (default: 3).",
    type=int,
)
@click.option(
    "-m", "--markdown",
    is_flag=True,
    help="Output in Markdown format (default: plain text).",
)
@click.option(
    "--llm",
    is_flag=True,
    help="Polish the standup with an LLM (requires OPENAI_API_KEY).",
)
@click.option(
    "--model",
    default=None,
    help="LLM model name (default: gpt-4o-mini, or set STANDUP_MODEL env var).",
)
@click.option(
    "--weekly",
    is_flag=True,
    help="Generate a structured weekly report (groups by day, adds summary section).",
)
@click.option(
    "--risk",
    is_flag=True,
    help="Scan for risky commits: late-night, Friday evening, oversized diffs, reverts, sensitive files.",
)
@click.option(
    "-a", "--author",
    default=None,
    help="Filter commits by author name (supports git's --author patterns).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="List repos found without generating a standup.",
)
@click.option(
    "-o", "--output",
    default=None,
    help="Write output to file instead of stdout.",
    type=click.Path(),
)
def cli(
    root_dir: str,
    since: int | None,
    depth: int,
    markdown: bool,
    llm: bool,
    model: str | None,
    weekly: bool,
    risk: bool,
    author: str | None,
    dry_run: bool,
    output: str | None,
) -> None:
    """Generate a daily standup summary from your git commits.

    Scans all git repositories under ROOT_DIR for commits made
    in the last N hours, then generates a clean bullet-point summary.

    Examples:

        standup                                    # Daily standup, last 24h
        standup -d ~/projects -w 8                 # Last 8h
        standup --weekly                           # Weekly report, last 7 days
        standup --weekly --markdown -o weekly.md   # Weekly in Markdown
        standup --risk                             # Daily + risk detection
        standup --weekly --risk                    # Weekly report + risks
        standup --llm                              # AI-polished daily standup
        standup --weekly --llm                     # AI-polished weekly report
    """
    # Default: 24h for daily, 168h (7 days) for weekly
    since_hours = since or (168 if weekly else 24)

    console.print(f"[dim]Scanning for git repos under [bold]{root_dir}[/bold]...[/dim]")

    root = Path(root_dir).expanduser().resolve()

    # Detailed mode needed when risk detection is on (for sensitive file checking)
    detailed = risk
    reports = scan_all(root, since_hours=since_hours, max_depth=depth, detailed=detailed, author=author or "")

    if dry_run:
        if not reports:
            console.print("[yellow]No repos with recent commits found.[/yellow]")
            return
        console.print(f"\n[bold]Found {len(reports)} repo(s) with activity:[/bold]")
        for r in reports:
            detail_parts = [f"{len(r.commits)} commits on [{r.branch}]"]
            if r.earliest and r.latest:
                detail_parts.append(f"{r.earliest.strftime('%m/%d %H:%M')} – {r.latest.strftime('%m/%d %H:%M')}")
            console.print(f"  • {r.repo_name} [dim]({r.repo_path})[/dim] — {', '.join(detail_parts)}")
        return

    # --- Risk analysis (runs regardless of output mode if --risk is set) ---
    risk_text = ""
    risk_section = ""
    if risk:
        from .risk import analyze_risks, format_risk_section, risk_summary
        all_commits = [c for r in reports for c in r.commits]
        risks = analyze_risks(all_commits)

        if risks:
            risk_section = format_risk_section(risks, compact=not weekly)
            # For LLM: pass a compact representation
            risk_text = "\n".join(
                f"[{r.level.upper()}] {r.category}: {r.message} ({r.repo} @ {r.commit_hash})"
                for r in risks
            )
        else:
            console.print("[dim]✅ No risks detected in scanned commits.[/dim]")

    # --- LLM mode ---
    if llm:
        if not os.environ.get("OPENAI_API_KEY"):
            console.print(
                "[red]Error:[/red] OPENAI_API_KEY environment variable is required for --llm mode.\n"
                "[dim]Set it with: export OPENAI_API_KEY=sk-...[/dim]"
            )
            sys.exit(1)

        if weekly:
            from .llm import polish_weekly_with_llm
            with console.status("[bold green]Calling LLM to polish your weekly report...[/bold green]"):
                result = polish_weekly_with_llm(reports, model=model, risk_data=risk_text)
        else:
            from .llm import polish_with_llm
            with console.status("[bold green]Calling LLM to polish your standup...[/bold green]"):
                result = polish_with_llm(reports, model=model, risk_data=risk_text)

        # Append risk section after LLM output if risks were detected
        if risk_section:
            result += "\n" + risk_section

    # --- Non-LLM modes ---
    elif weekly:
        if markdown:
            result = generate_weekly_markdown(reports, since_hours)
        else:
            result = generate_weekly(reports, since_hours)

        # Append risk section
        if risk_section:
            result += "\n" + risk_section

    elif markdown:
        result = generate_markdown(reports, since_hours)
        if risk_section:
            result += "\n\n---\n" + risk_section

    else:
        result = generate_plain(reports, since_hours)
        if risk_section:
            result += "\n" + risk_section

    # --- Output ---
    if output:
        Path(output).write_text(result, encoding="utf-8")
        console.print(f"[green]✅ Report written to [bold]{output}[/bold][/green]")
    else:
        if markdown or llm:
            console.print(result)
        else:
            console.print(Panel(
                result,
                title="Weekly Report" if weekly else "Daily Standup",
                border_style="green",
            ))


def main() -> None:
    """Entry point for console_scripts."""
    cli()


if __name__ == "__main__":
    main()
