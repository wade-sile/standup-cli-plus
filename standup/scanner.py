"""Git commit scanner — collects your work from the last 24 hours."""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple


class Commit(NamedTuple):
    repo: str
    branch: str
    hash: str
    message: str
    timestamp: datetime
    files_changed: int
    insertions: int
    deletions: int
    files: list[str] = []  # populated only when detailed=True


class RepoReport(NamedTuple):
    repo_path: str
    repo_name: str
    branch: str
    commits: list[Commit]
    earliest: datetime | None
    latest: datetime | None


def _get_changed_files(repo: Path, commit_hash: str) -> list[str]:
    """Get the list of files changed in a specific commit."""
    try:
        result = subprocess.run(
            [
                "git", "-C", str(repo), "diff-tree",
                "--no-commit-id", "--name-only", "-r", commit_hash,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return []
        return [f for f in result.stdout.strip().splitlines() if f]
    except (subprocess.TimeoutExpired, OSError):
        return []


def find_git_repos(root: str | Path = ".", max_depth: int = 3) -> list[Path]:
    """Recursively find git repos under `root` up to `max_depth` deep.

    Also checks the root directory itself — if you're standing in a git repo,
    it will be found.
    """
    repos: list[Path] = []
    root = Path(root).expanduser().resolve()

    # Check root itself first
    if (root / ".git").exists():
        repos.append(root)

    for entry in root.iterdir():
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        git_dir = entry / ".git"
        if git_dir.exists():
            repos.append(entry)
        elif max_depth > 1:
            repos.extend(find_git_repos(entry, max_depth - 1))

    return repos


def _run_git_log(repo: Path, since: datetime) -> list[str]:
    """Run `git log` in `repo` and return raw lines."""
    try:
        result = subprocess.run(
            [
                "git", "-C", str(repo), "log",
                "--all",
                f"--since={since.isoformat()}",
                "--format=%H%n%an%n%aI%n%s",
                "--shortstat",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            return []
        return result.stdout.strip().splitlines()
    except (subprocess.TimeoutExpired, OSError):
        return []


def _get_branch(repo: Path) -> str:
    """Get the current branch name of a repo."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() or "unknown"
    except (subprocess.TimeoutExpired, OSError):
        return "unknown"


def _parse_shortstat(line: str) -> tuple[int, int, int]:
    """Parse a `--shortstat` line like ' 3 files changed, 12 insertions(+), 4 deletions(-)'."""
    files = insertions = deletions = 0
    parts = line.split(",")
    for p in parts:
        p = p.strip()
        if "file" in p:
            files = int(p.split()[0])
        elif "insertion" in p:
            insertions = int(p.split()[0])
        elif "deletion" in p:
            deletions = int(p.split()[0])
    return files, insertions, deletions


def scan_repo(repo: Path, since: datetime, detailed: bool = False) -> RepoReport:
    """Scan a single repo for commits since `since`.

    When `detailed=True`, also collects changed file paths for each commit
    (used by risk detection to flag sensitive files).
    """
    repo_name = repo.name
    branch = _get_branch(repo)
    lines = _run_git_log(repo, since)

    commits: list[Commit] = []
    i = 0
    while i < len(lines):
        if not lines[i]:
            i += 1
            continue
        # Parse commit block: hash, author, iso-date, message
        if len(lines) - i < 4:
            break

        full_hash = lines[i]
        commit_hash = full_hash[:8]
        # skip author line
        try:
            ts = datetime.fromisoformat(lines[i + 2])
        except ValueError:
            i += 1
            continue
        message = lines[i + 3]
        i += 4

        # Consume blank lines between message and shortstat (or next commit)
        while i < len(lines) and not lines[i]:
            i += 1

        # Parse optional shortstat (starts with whitespace)
        files_changed_count = insertions = deletions = 0
        if i < len(lines) and lines[i].startswith(" "):
            files_changed_count, insertions, deletions = _parse_shortstat(lines[i])
            i += 1

        # Collect file names if detailed mode
        changed_files: list[str] = []
        if detailed:
            changed_files = _get_changed_files(repo, full_hash)

        commits.append(Commit(
            repo=repo_name,
            branch=branch,
            hash=commit_hash,
            message=message,
            timestamp=ts,
            files_changed=files_changed_count,
            insertions=insertions,
            deletions=deletions,
            files=changed_files,
        ))

    earliest = min((c.timestamp for c in commits), default=None)
    latest = max((c.timestamp for c in commits), default=None)

    return RepoReport(
        repo_path=str(repo),
        repo_name=repo_name,
        branch=branch,
        commits=sorted(commits, key=lambda c: c.timestamp, reverse=True),
        earliest=earliest,
        latest=latest,
    )


def scan_all(
    root: str | Path = ".",
    since_hours: int = 24,
    max_depth: int = 3,
    detailed: bool = False,
) -> list[RepoReport]:
    """Scan all repos under `root` for commits in the last `since_hours`.

    When `detailed=True`, also collects changed file paths for each commit
    (used by risk detection to flag sensitive files).
    """
    since = datetime.now() - timedelta(hours=since_hours)
    repos = find_git_repos(root, max_depth)

    reports: list[RepoReport] = []
    for repo in repos:
        report = scan_repo(repo, since, detailed=detailed)
        if report.commits:  # Only include repos with activity
            reports.append(report)

    return sorted(reports, key=lambda r: r.latest or datetime.min, reverse=True)
