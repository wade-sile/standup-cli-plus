"""Optional LLM integration for polished standup summaries.

Requires `pip install standup-cli[llm]` (adds the `openai` package).

Set OPENAI_API_KEY in your environment, or configure the endpoint for
any OpenAI-compatible provider (Claude via proxy, Ollama, etc.).
"""

from __future__ import annotations

import os

from .generator import generate_for_llm
from .scanner import RepoReport

_STANDUP_SYSTEM_PROMPT = """You are a helpful assistant that turns raw git commit data into a
professional daily standup summary. Follow these rules:

1. Group work by project/repo.
2. For each repo, write 1-3 bullet points describing what was accomplished.
3. Keep it concise — the whole standup should fit in a Slack message.
4. Use a friendly, professional tone. Avoid jargon unless it's in the commits.
5. If there are bug fixes, call them out explicitly.
6. End with a single-line "Plan for today" section if you can infer next steps.
7. Never invent work that isn't in the commits.
8. Format in Markdown suitable for Slack/Teams.
"""

_WEEKLY_SYSTEM_PROMPT = """You are a helpful assistant that turns a week's worth of git commits
into a structured weekly report. Follow these rules:

1. Organize the report into these sections:
   ## 本周完成 (Completed This Week)
   - Group by project/repo. For each project, write concise bullet points summarizing accomplishments.
   - Focus on outcomes, not just activity. "Shipped rate limiting" > "Added rate limiting code".

   ## 进行中 (In Progress)
   - Identify work that appears to be ongoing based on repeated commits to the same area.
   - Note any feature branches that have activity but haven't been merged.

   ## 下周计划 (Next Week Plan)
   - Based on the trajectory of this week's work, suggest 2-4 likely next steps.
   - Only suggest things that logically follow from the commits you see.

   ## 风险和阻塞 (Risks & Blockers)
   - If the user provides risk alerts, incorporate the most important ones.
   - Flag any patterns: lots of late-night commits, oversized PRs, reverts.
   - If no risks are provided, write "No significant risks identified."

2. Keep each section concise — the full report should be scannable in 2 minutes.
3. Use a professional but approachable tone.
4. Never invent work or risks that aren't in the data.
5. Format in Markdown suitable for a team wiki or Slack long post.
6. Include key stats at the top: total commits, repos touched, lines changed.
"""


def _get_client():
    """Lazy-import the OpenAI client."""
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError(
            "The `openai` package is required for LLM mode. "
            "Install it with: pip install standup-cli[llm]"
        )

    base_url = os.environ.get("STANDUP_LLM_URL") or os.environ.get("OPENAI_BASE_URL")
    api_key = os.environ.get("OPENAI_API_KEY", "")
    kwargs = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


def polish_with_llm(
    reports: list[RepoReport],
    model: str | None = None,
    extra_context: str = "",
    risk_data: str = "",
) -> str:
    """Use an LLM to turn raw commits into a polished daily standup.

    Args:
        reports: Scanned repo reports with commits.
        model: Model name (defaults to STANDUP_MODEL env var or "gpt-4o-mini").
        extra_context: Additional context to include (e.g. "Working on auth refactor").
        risk_data: Pre-formatted risk analysis string to include in prompt.

    Returns:
        Polished Markdown standup string.
    """
    client = _get_client()
    model = model or os.environ.get("STANDUP_MODEL", "gpt-4o-mini")

    raw_data = generate_for_llm(reports)
    if not raw_data.strip():
        return "No commits found for the selected time range."

    user_prompt = f"""Here are my git commits from the last 24 hours:

{raw_data}

"""
    if risk_data:
        user_prompt += f"Risk analysis:\n{risk_data}\n\n"

    if extra_context:
        user_prompt += f"Additional context: {extra_context}\n"

    user_prompt += "\nGenerate my daily standup summary."

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _STANDUP_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.4,
        max_tokens=800,
    )

    return response.choices[0].message.content or "(LLM returned empty response)"


def polish_weekly_with_llm(
    reports: list[RepoReport],
    model: str | None = None,
    extra_context: str = "",
    risk_data: str = "",
) -> str:
    """Use an LLM to turn a week of commits into a structured weekly report.

    Args:
        reports: Scanned repo reports with commits.
        model: Model name (defaults to STANDUP_MODEL env var or "gpt-4o-mini").
        extra_context: Additional context (e.g. "Sprint 12 focused on auth refactor").
        risk_data: Pre-formatted risk analysis string to include in prompt.

    Returns:
        Polished Markdown weekly report with sections:
        本周完成 / 进行中 / 下周计划 / 风险和阻塞
    """
    client = _get_client()
    model = model or os.environ.get("STANDUP_MODEL", "gpt-4o-mini")

    raw_data = generate_for_llm(reports, weekly=True)
    if not raw_data.strip():
        return "No commits found for the selected time range."

    user_prompt = f"""Here are my git commits from the last 7 days:

{raw_data}

"""
    if risk_data:
        user_prompt += f"Risk analysis:\n{risk_data}\n\n"

    if extra_context:
        user_prompt += f"Additional context: {extra_context}\n"

    user_prompt += "\nGenerate my structured weekly report."

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _WEEKLY_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.4,
        max_tokens=1500,
    )

    return response.choices[0].message.content or "(LLM returned empty response)"
