"""Standup text generation from commit data."""

from collections import defaultdict
from datetime import datetime, timedelta

from .scanner import Commit, RepoReport


def _categorize_commit(commit: Commit) -> str:
    """Guess the category of a commit from its message."""
    msg_lower = commit.message.lower()

    categories = [
        ("fix", ["fix", "bug", "patch", "hotfix", "resolve", "issue #"]),
        ("feat", ["feat", "add", "implement", "introduce", "support"]),
        ("refactor", ["refactor", "clean", "simplify", "extract", "reorganize"]),
        ("chore", ["chore", "bump", "update dep", "upgrade", "deps", "lock"]),
        ("docs", ["doc", "readme", "comment", "changelog"]),
        ("test", ["test", "spec", "coverage", "snapshot"]),
        ("perf", ["perf", "optimize", "speed", "faster", "slow", "cache"]),
        ("style", ["style", "format", "lint", "prettier", "eslint"]),
    ]

    for cat, keywords in categories:
        if any(kw in msg_lower for kw in keywords):
            return cat

    return "other"


def generate_plain(reports: list[RepoReport], since_hours: int = 24) -> str:
    """Generate a plain-text standup summary without LLM."""
    if not reports:
        return f"No commits found in the last {since_hours}h. 🏖️"

    total_commits = sum(len(r.commits) for r in reports)
    total_files = sum(sum(c.files_changed for c in r.commits) for r in reports)
    total_insertions = sum(sum(c.insertions for c in r.commits) for r in reports)
    total_deletions = sum(sum(c.deletions for c in r.commits) for r in reports)

    lines = [
        f"📋 Standup — {datetime.now().strftime('%A, %B %d %Y')}",
        f"   Last {since_hours}h · {len(reports)} repo(s) · {total_commits} commits",
        f"   +{total_insertions} / -{total_deletions} lines across {total_files} files",
        "",
    ]

    for report in reports:
        time_range = ""
        if report.earliest and report.latest:
            time_range = f" ({report.earliest.strftime('%H:%M')} – {report.latest.strftime('%H:%M')})"
        lines.append(f"▸ {report.repo_name} [{report.branch}]{time_range} — {len(report.commits)} commits")

        for commit in report.commits:
            cat = _categorize_commit(commit)
            cat_icon = {
                "fix": "🐛", "feat": "✨", "refactor": "♻️",
                "chore": "🔧", "docs": "📝", "test": "✅",
                "perf": "⚡", "style": "🎨", "other": "•",
            }[cat]
            ts = commit.timestamp.strftime("%H:%M")
            diffstat = ""
            if commit.files_changed:
                diffstat = f" ({commit.files_changed}f, +{commit.insertions}/-{commit.deletions})"
            lines.append(f"  {cat_icon} [{ts}] {commit.message}{diffstat}")

        lines.append("")

    # Summary section
    lines.append("─" * 50)
    lines.append("🎯 TL;DR")
    lines.append(f"   • Worked across {len(reports)} repo(s) on {total_commits} commits")
    lines.append(f"   • Touched {total_files} files (+{total_insertions} / -{total_deletions} lines)")

    # Category breakdown
    all_commits = [c for r in reports for c in r.commits]
    cats: dict[str, int] = {}
    for c in all_commits:
        cat = _categorize_commit(c)
        cats[cat] = cats.get(cat, 0) + 1
    if cats:
        lines.append("   • Breakdown: " + ", ".join(
            f"{count} {cat}" for cat, count in sorted(cats.items(), key=lambda x: -x[1])
        ))

    return "\n".join(lines)


def generate_markdown(reports: list[RepoReport], since_hours: int = 24) -> str:
    """Generate a Markdown standup suitable for Slack, Teams, or a PR comment."""
    if not reports:
        return f"📋 _No commits in the last {since_hours}h._ 🏖️"

    total_commits = sum(len(r.commits) for r in reports)
    total_files = sum(sum(c.files_changed for c in r.commits) for r in reports)

    lines = [
        f"## 📋 Standup — {datetime.now().strftime('%A, %B %d')}",
        "",
        f"**{total_commits} commits** across **{len(reports)} repos** · **{total_files} files** touched",
        "",
    ]

    for report in reports:
        lines.append(f"### {report.repo_name} (`{report.branch}`)")
        for commit in report.commits:
            cat = _categorize_commit(commit)
            ts = commit.timestamp.strftime("%H:%M")
            lines.append(f"- `{commit.hash}` [{ts}] {commit.message}")
        lines.append("")

    return "\n".join(lines)


def generate_for_llm(reports: list[RepoReport], weekly: bool = False) -> str:
    """Generate a compact representation for LLM processing.

    Args:
        reports: Scanned repo reports with commits.
        weekly: If True, include full timestamps with date for weekly context.
    """
    entries: list[str] = []
    for report in reports:
        for commit in report.commits:
            ts_format = "%a %m/%d %H:%M" if weekly else "%H:%M"
            entries.append(
                f"[{report.repo_name}/{report.branch}] {commit.hash} "
                f"{commit.timestamp.strftime(ts_format)} "
                f"{commit.message} "
                f"(files: {commit.files_changed}, +{commit.insertions}/-{commit.deletions})"
            )
    return "\n".join(entries)


# ---- Weekly Report Generators ----


def _day_label(date: datetime, today: datetime) -> str:
    """Human-readable day label relative to today."""
    delta = (today.date() - date.date()).days
    if delta == 0:
        return f"Today ({date.strftime('%A, %B %d')})"
    elif delta == 1:
        return f"Yesterday ({date.strftime('%A, %B %d')})"
    else:
        return date.strftime('%A, %B %d')


def generate_weekly(reports: list[RepoReport], since_hours: int = 168) -> str:
    """Generate a structured weekly report grouped by day."""
    now = datetime.now()
    since = now - timedelta(hours=since_hours)
    all_commits = [c for r in reports for c in r.commits]

    if not all_commits:
        return f"No commits found in the last {since_hours}h ({since_hours // 24} days). 🏖️"

    total_commits = len(all_commits)
    total_files = sum(c.files_changed for c in all_commits)
    total_insertions = sum(c.insertions for c in all_commits)
    total_deletions = sum(c.deletions for c in all_commits)

    # Group commits by day
    by_day: dict[str, list[Commit]] = defaultdict(list)
    for c in all_commits:
        day_key = c.timestamp.strftime('%Y-%m-%d')
        by_day[day_key].append(c)

    sorted_days = sorted(by_day.keys())

    lines = [
        f"📋 Weekly Report — {since.strftime('%B %d')} – {now.strftime('%B %d, %Y')}",
        f"   Last {since_hours // 24} days · {len(reports)} repo(s) · {total_commits} commits",
        f"   +{total_insertions} / -{total_deletions} lines across {total_files} files",
        "",
    ]

    # Day-by-day breakdown
    for day_key in sorted_days:
        day_commits = by_day[day_key]
        day_date = datetime.strptime(day_key, '%Y-%m-%d')
        label = _day_label(day_date, now)

        lines.append(f"## {label}")
        lines.append(f"   {len(day_commits)} commit(s)")

        # Group by repo within the day
        by_repo: dict[str, list[Commit]] = defaultdict(list)
        for c in day_commits:
            by_repo[c.repo].append(c)

        for repo_name, repo_commits in sorted(by_repo.items()):
            branch = repo_commits[0].branch
            time_range = ""
            earliest = min(c.timestamp for c in repo_commits)
            latest = max(c.timestamp for c in repo_commits)
            if earliest != latest:
                time_range = f" ({earliest.strftime('%H:%M')} – {latest.strftime('%H:%M')})"
            else:
                time_range = f" ({earliest.strftime('%H:%M')})"

            lines.append(f"  ▸ {repo_name} [{branch}]{time_range} — {len(repo_commits)} commit(s)")

            for commit in repo_commits:
                cat = _categorize_commit(commit)
                cat_icon = {
                    "fix": "🐛", "feat": "✨", "refactor": "♻️",
                    "chore": "🔧", "docs": "📝", "test": "✅",
                    "perf": "⚡", "style": "🎨", "other": "•",
                }[cat]
                ts = commit.timestamp.strftime("%H:%M")
                diffstat = ""
                if commit.files_changed:
                    diffstat = f" ({commit.files_changed}f, +{commit.insertions}/-{commit.deletions})"
                lines.append(f"    {cat_icon} [{ts}] {commit.message}{diffstat}")

            lines.append("")

        lines.append("")

    # Weekly Summary
    lines.append("─" * 50)
    lines.append("📊 Weekly Summary")

    # Most active day
    day_counts = [(d, len(by_day[d])) for d in sorted_days]
    most_active = max(day_counts, key=lambda x: x[1])
    most_active_date = datetime.strptime(most_active[0], '%Y-%m-%d')
    lines.append(f"   • Most active day: {most_active_date.strftime('%A')} ({most_active[1]} commits)")

    # Most active repo
    repo_counts: dict[str, int] = defaultdict(int)
    for c in all_commits:
        repo_counts[c.repo] += 1
    top_repo = max(repo_counts, key=lambda k: repo_counts[k])
    lines.append(f"   • Most active repo: {top_repo} ({repo_counts[top_repo]} commits)")

    # Daily average
    active_days = len(sorted_days)
    avg = total_commits / max(active_days, 1)
    lines.append(f"   • Daily average: {avg:.1f} commits/day")

    # Category breakdown
    cats: dict[str, int] = {}
    for c in all_commits:
        cat = _categorize_commit(c)
        cats[cat] = cats.get(cat, 0) + 1
    if cats:
        lines.append("   • Breakdown: " + ", ".join(
            f"{count} {cat}" for cat, count in sorted(cats.items(), key=lambda x: -x[1])
        ))

    # Repo summary table
    lines.append("")
    lines.append("   Repo breakdown:")
    for repo_name, count in sorted(repo_counts.items(), key=lambda x: -x[1]):
        lines.append(f"     - {repo_name}: {count} commits")

    return "\n".join(lines)


def generate_weekly_markdown(reports: list[RepoReport], since_hours: int = 168) -> str:
    """Generate a Markdown weekly report suitable for Slack, Teams, or Notion."""
    now = datetime.now()
    since = now - timedelta(hours=since_hours)
    all_commits = [c for r in reports for c in r.commits]

    if not all_commits:
        return f"📋 _No commits in the last {since_hours // 24} days._ 🏖️"

    total_commits = len(all_commits)
    total_files = sum(c.files_changed for c in all_commits)
    total_insertions = sum(c.insertions for c in all_commits)
    total_deletions = sum(c.deletions for c in all_commits)

    # Group by day
    by_day: dict[str, list[Commit]] = defaultdict(list)
    for c in all_commits:
        day_key = c.timestamp.strftime('%Y-%m-%d')
        by_day[day_key].append(c)

    sorted_days = sorted(by_day.keys())

    lines = [
        f"## 📋 Weekly Report — {since.strftime('%B %d')} – {now.strftime('%B %d, %Y')}",
        "",
        f"**{total_commits} commits** across **{len(reports)} repos** · "
        f"**{total_files} files** (+{total_insertions}/-{total_deletions})",
        "",
        "---",
        "",
    ]

    for day_key in sorted_days:
        day_commits = by_day[day_key]
        day_date = datetime.strptime(day_key, '%Y-%m-%d')
        label = _day_label(day_date, now)

        lines.append(f"### {label}")
        lines.append("")

        by_repo: dict[str, list[Commit]] = defaultdict(list)
        for c in day_commits:
            by_repo[c.repo].append(c)

        for repo_name, repo_commits in sorted(by_repo.items()):
            branch = repo_commits[0].branch
            lines.append(f"**{repo_name}** (`{branch}`) — {len(repo_commits)} commits")
            for commit in repo_commits:
                ts = commit.timestamp.strftime("%H:%M")
                lines.append(f"- `{commit.hash}` [{ts}] {commit.message}")
            lines.append("")

    # Summary
    lines.append("---")
    lines.append("")
    lines.append("### 📊 Summary")
    lines.append("")

    repo_counts: dict[str, int] = defaultdict(int)
    for c in all_commits:
        repo_counts[c.repo] += 1

    lines.append("| Repo | Commits |")
    lines.append("|------|---------|")
    for repo_name, count in sorted(repo_counts.items(), key=lambda x: -x[1]):
        lines.append(f"| {repo_name} | {count} |")
    lines.append("")

    days_active = len(sorted_days)
    lines.append(f"- **{days_active}** active days · avg **{total_commits / max(days_active, 1):.1f}** commits/day")
    lines.append(f"- **+{total_insertions}** / **-{total_deletions}** lines across **{total_files}** files")

    return "\n".join(lines)
