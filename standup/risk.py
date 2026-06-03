"""Risk detection for git commits.

Analyzes commits for suspicious patterns:
- 🌙 Late-night commits (potential burnout)
- 😬 Friday evening commits (risky last-minute changes)
- ⚠️ Oversized diffs (hard to review)
- 🔄 Revert commits (something broke)
- 🚨 Sensitive file touches (.env, credentials, secrets)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .scanner import Commit, RepoReport

# Sensitive file patterns that should raise a flag
_SENSITIVE_PATTERNS = [
    ".env",
    ".env.",
    "credentials",
    "credential",
    "secret",
    "secrets",
    ".pem",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "private key",
    "private_key",
    ".key",
    "token",
    "password",
    "passwd",
    "config.yml",
    "config.yaml",
    "production.yml",
    ".htpasswd",
    "master.key",
    "service-account",
    "service_account",
    ".p12",
    ".pfx",
    "keystore",
    ".jks",
    "connectionString",
    "connection_string",
]


@dataclass
class Risk:
    """A detected risk in a commit."""

    level: str  # "warning" | "critical"
    category: str  # see _RISK_CATEGORIES
    message: str  # human-readable description
    commit_hash: str
    commit_message: str
    repo: str
    timestamp: datetime


_RISK_CATEGORIES = {
    "late_night": {
        "icon": "🌙",
        "label": "Late-night commit",
        "level": "warning",
        "description": "Committed outside normal working hours (23:00–06:00). May indicate crunch or burnout risk.",
    },
    "friday_evening": {
        "icon": "😬",
        "label": "Friday evening commit",
        "level": "warning",
        "description": "Committed after 5pm on a Friday. Risky — if something breaks, it ruins someone's weekend.",
    },
    "oversized": {
        "icon": "⚠️",
        "label": "Oversized diff",
        "level": "warning",
        "description": "Single commit changed more than 500 lines. Hard to review, easy to miss bugs.",
    },
    "revert": {
        "icon": "🔄",
        "label": "Revert commit",
        "level": "critical",
        "description": "A previous change had to be rolled back. Something went wrong — worth understanding why.",
    },
    "sensitive_file": {
        "icon": "🚨",
        "label": "Sensitive file touched",
        "level": "critical",
        "description": "Modified a file that may contain secrets or credentials. Double-check you didn't leak anything.",
    },
    "merge_noop": {
        "icon": "🔀",
        "label": "Empty merge commit",
        "level": "warning",
        "description": "Merge commit with no diff — might be accidental or indicate branch management issues.",
    },
}


def _filename_matches_sensitive(filepath: str) -> bool:
    """Check if a file path matches any sensitive pattern."""
    lower = filepath.lower()
    basename = lower.rsplit("/", 1)[-1] if "/" in lower else lower
    basename = basename.rsplit("\\", 1)[-1] if "\\" in basename else basename

    for pattern in _SENSITIVE_PATTERNS:
        if pattern in lower or pattern in basename:
            return True
    return False


def analyze_risks(reports: list[RepoReport] | list[Commit]) -> list[Risk]:
    """Analyze commits for risky patterns.

    Accepts either a list of RepoReports or a flat list of Commits.
    Returns detected risks sorted by level (critical first) then category.
    """
    # Normalize to flat commit list
    commits: list[Commit] = []
    for item in reports:
        if isinstance(item, RepoReport):
            commits.extend(item.commits)
        elif isinstance(item, Commit):
            commits.append(item)

    risks: list[Risk] = []

    for commit in commits:
        # 1. Late-night detection (23:00–06:00)
        hour = commit.timestamp.hour
        if hour >= 23 or hour <= 5:
            risks.append(Risk(
                level="warning",
                category="late_night",
                message=f"Committed at {commit.timestamp.strftime('%H:%M')} — potential late-night crunch.",
                commit_hash=commit.hash,
                commit_message=commit.message,
                repo=commit.repo,
                timestamp=commit.timestamp,
            ))

        # 2. Friday evening (after 5pm)
        if commit.timestamp.weekday() == 4 and hour >= 17:
            risks.append(Risk(
                level="warning",
                category="friday_evening",
                message=f"Friday {commit.timestamp.strftime('%H:%M')} commit — last-minute change before the weekend.",
                commit_hash=commit.hash,
                commit_message=commit.message,
                repo=commit.repo,
                timestamp=commit.timestamp,
            ))

        # 3. Oversized diff (>500 total lines changed)
        total_lines = commit.insertions + commit.deletions
        if total_lines > 500:
            risks.append(Risk(
                level="warning",
                category="oversized",
                message=f"Large diff: +{commit.insertions}/-{commit.deletions} ({total_lines} lines). Consider splitting into smaller commits.",
                commit_hash=commit.hash,
                commit_message=commit.message,
                repo=commit.repo,
                timestamp=commit.timestamp,
            ))

        # 4. Revert commit
        if "revert" in commit.message.lower():
            risks.append(Risk(
                level="critical",
                category="revert",
                message=f"Revert detected: \"{commit.message[:80]}\"",
                commit_hash=commit.hash,
                commit_message=commit.message,
                repo=commit.repo,
                timestamp=commit.timestamp,
            ))

        # 5. Sensitive file detection (only if file list is available)
        for filepath in commit.files:
            if _filename_matches_sensitive(filepath):
                risks.append(Risk(
                    level="critical",
                    category="sensitive_file",
                    message=f"Potentially sensitive file modified: `{filepath}`. Verify no secrets were committed.",
                    commit_hash=commit.hash,
                    commit_message=commit.message,
                    repo=commit.repo,
                    timestamp=commit.timestamp,
                ))
                break  # one risk per commit for sensitive files

        # 6. Merge commit with no diff (empty merge)
        if (
            commit.message.lower().startswith("merge")
            and commit.files_changed == 0
            and commit.insertions == 0
            and commit.deletions == 0
        ):
            risks.append(Risk(
                level="warning",
                category="merge_noop",
                message="Empty merge commit — no files changed. May be accidental or indicate branch issues.",
                commit_hash=commit.hash,
                commit_message=commit.message,
                repo=commit.repo,
                timestamp=commit.timestamp,
            ))

    # Sort: critical first, then by category
    level_order = {"critical": 0, "warning": 1}
    risks.sort(key=lambda r: (level_order.get(r.level, 2), r.category, r.timestamp))

    return risks


def format_risk_section(risks: list[Risk], compact: bool = False) -> str:
    """Format risks into a human-readable section.

    Args:
        risks: List of detected risks.
        compact: If True, output one line per risk (for daily standup).
                 If False, output detailed format (for weekly report).

    Returns:
        Formatted multi-line string, or empty string if no risks.
    """
    if not risks:
        return ""

    criticals = [r for r in risks if r.level == "critical"]
    warnings = [r for r in risks if r.level == "warning"]

    lines = []

    if compact:
        # Compact format for daily standup
        lines.append("")
        lines.append("⚠️  Risk Alerts")
        lines.append("─" * 40)

        for r in criticals:
            icon = _RISK_CATEGORIES[r.category]["icon"]
            lines.append(f"  {icon} [CRITICAL] {r.message} ({r.repo} @ {r.commit_hash})")

        for r in warnings:
            icon = _RISK_CATEGORIES[r.category]["icon"]
            ts = r.timestamp.strftime("%H:%M")
            lines.append(f"  {icon} [{ts}] {r.message} ({r.repo} @ {r.commit_hash})")

        lines.append(f"  • {len(criticals)} critical, {len(warnings)} warnings")
    else:
        # Detailed format for weekly report
        lines.append("")
        lines.append("⚠️  Risk Alerts")
        lines.append("─" * 50)

        if not criticals and not warnings:
            lines.append("  ✅ No risks detected this week. Great job!")
            return "\n".join(lines)

        if criticals:
            lines.append(f"  🔴 Critical ({len(criticals)}):")
            for r in criticals:
                icon = _RISK_CATEGORIES[r.category]["icon"]
                ts = r.timestamp.strftime('%a %H:%M')
                lines.append(f"    {icon} {r.message}")
                lines.append(f"       Repo: {r.repo} · {r.commit_hash} · {ts}")
                lines.append("")

        if warnings:
            lines.append(f"  🟡 Warnings ({len(warnings)}):")
            # Group by category for cleaner output
            by_cat: dict[str, list[Risk]] = {}
            for r in warnings:
                by_cat.setdefault(r.category, []).append(r)

            for cat, cat_risks in by_cat.items():
                icon = _RISK_CATEGORIES[cat]["icon"]
                label = _RISK_CATEGORIES[cat]["label"]
                lines.append(f"    {icon} {label}: {len(cat_risks)} occurrence(s)")
                for r in cat_risks[:3]:  # max 3 examples per category
                    ts = r.timestamp.strftime('%a %H:%M')
                    lines.append(f"       • {r.repo} @ {r.commit_hash} [{ts}] — {r.commit_message[:60]}")
                if len(cat_risks) > 3:
                    lines.append(f"       • ... and {len(cat_risks) - 3} more")

            lines.append("")

    return "\n".join(lines)


def has_critical_risks(risks: list[Risk]) -> bool:
    """Check if any critical risks were found (useful for CI exit codes)."""
    return any(r.level == "critical" for r in risks)


def risk_summary(risks: list[Risk]) -> str:
    """Generate a one-line summary of risk counts."""
    if not risks:
        return "✅ No risks detected"
    criticals = sum(1 for r in risks if r.level == "critical")
    warnings = sum(1 for r in risks if r.level == "warning")
    parts = []
    if criticals:
        parts.append(f"🔴 {criticals} critical")
    if warnings:
        parts.append(f"🟡 {warnings} warning")
    return ", ".join(parts)
