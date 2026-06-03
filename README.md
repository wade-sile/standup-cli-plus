# 📋 standup-cli

> Generate daily standups and weekly reports from your git commits — in seconds.  
> Built-in risk detection flags suspicious commits before they become incidents.

Scans all your local git repos for commits made in the last N hours, auto-categorizes them, and generates a clean summary. **Weekly mode** structures a full week into a scannable report. **Risk mode** catches late-night commits, oversized diffs, sensitive file touches, and reverts. Optionally polish everything with an LLM.

<p align="center">
  <img src="https://img.shields.io/pypi/v/standup-cli?color=blue" alt="PyPI">
  <img src="https://img.shields.io/pypi/pyversions/standup-cli" alt="Python">
  <img src="https://img.shields.io/github/license/yourname/standup-cli" alt="License">
</p>

---

## ⚡ Quick Start

```bash
pip install standup-cli
standup                          # daily standup, last 24h
standup --weekly                 # weekly report, last 7 days
standup --risk                   # daily + risk detection
standup --weekly --risk          # weekly + risk alerts
```

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔍 **Auto-discovery** | Finds all git repos in a directory tree (depth configurable) |
| 📊 **Smart categorization** | Commits auto-labeled: ✨ feat, 🐛 fix, ♻️ refactor, 📝 docs, ✅ test, ⚡ perf, 🎨 style, 🔧 chore |
| 📅 **Weekly reports** | Groups commits by day, adds summary stats, repo breakdown |
| 🚨 **Risk detection** | Flags 6 types of risky commits (see below) |
| 🤖 **LLM polish** | GPT-4o, Claude, or Ollama — structured weekly sections with 本周完成/进行中/下周计划/风险和阻塞 |
| 📝 **Markdown output** | Paste directly into Slack, Teams, Notion, or save as `.md` |
| ⚡ **Fast** | Pure subprocess git calls, no heavy dependencies |

---

## 📅 Daily Standup

```bash
standup                          # last 24h, current dir
standup -d ~/projects -w 8       # last 8h, scan ~/projects
standup -m                       # Markdown output
standup -a "张三"                 # filter by author
standup -o standup.md            # save to file
```

```
📋 Standup — Wednesday, June 03 2026
   Last 24h · 3 repo(s) · 12 commits
   +342 / -89 lines across 17 files

▸ api-server [main] (09:15 – 17:42) — 5 commits
  ✨ [10:23] Add rate limiting middleware (3f, +45/-2)
  🐛 [13:07] Fix pagination cursor leak (2f, +12/-8)
  ♻️ [15:30] Extract auth logic to service layer (4f, +87/-34)
  🔧 [16:01] Bump dependencies (1f, +8/-8)
  📝 [17:42] Document rate limit config (1f, +22/-0)

▸ dashboard [feature/v2] (11:00 – 16:45) — 4 commits
  ✨ [11:00] Add chart component library (3f, +156/-0)
  ...

──────────────────────────────────────────────────
🎯 TL;DR
   • Worked across 3 repo(s) on 12 commits
   • Touched 17 files (+342 / -89 lines)
   • Breakdown: 4 feat, 3 fix, 2 refactor, 2 chore, 1 docs
```

---

## 📅 Weekly Report

```bash
standup --weekly                 # last 7 days, grouped by day
standup --weekly -w 336          # last 14 days
standup --weekly --markdown      # Markdown for Slack/Notion
standup --weekly -o weekly.md    # save to file
standup --weekly --llm           # AI-polished with sections
```

```
📋 Weekly Report — June 02 – June 08, 2026
   Last 7 days · 5 repo(s) · 47 commits
   +2,341 / -892 lines across 89 files

## Monday, June 02
   8 commit(s)
  ▸ api-server [main] (09:15 – 17:42) — 5 commit(s)
    ✨ [10:23] Add rate limiting middleware (3f, +45/-2)
    🐛 [13:07] Fix pagination cursor leak (2f, +12/-8)
    ...
  ▸ dashboard [feature/v2] (11:00 – 16:45) — 3 commit(s)
    ...

## Tuesday, June 03
   12 commit(s)
    ...

──────────────────────────────────────────────────
📊 Weekly Summary
   • Most active day: Wednesday (14 commits)
   • Most active repo: api-server (22 commits)
   • Daily average: 6.7 commits/day
   • Breakdown: 12 feat, 8 fix, 6 refactor, 5 docs, 4 test, ...

   Repo breakdown:
     - api-server: 22 commits
     - dashboard: 14 commits
     - cli-tools: 8 commits
     - docs-site: 3 commits
```

### LLM Weekly Report

When using `--weekly --llm`, the AI generates a structured report with four sections:

```
## 本周完成 (Completed)
- api-server: Shipped rate limiting middleware, fixed pagination cursor leak
- dashboard: Added chart component library, applied design system tokens

## 进行中 (In Progress)
- Auth service refactoring (api-server, ~70% complete)
- Dashboard v2 migration (dashboard, early stage)

## 下周计划 (Next Week)
- Complete auth service extraction
- Begin dashboard v2 integration testing

## 风险和阻塞 (Risks & Blockers)
- 3 late-night commits — potential burnout risk
- 1 security revert — investigate root cause
```

---

## 🚨 Risk Detection

`--risk` scans every commit for suspicious patterns:

| Category | Icon | Level | Detection Rule |
|----------|------|-------|---------------|
| `sensitive_file` | 🚨 | **Critical** | Modified `.env`, `credentials`, `secrets`, `.pem`, `id_rsa`, `token`, `password`, `master.key`, `connection_string`, etc. |
| `revert` | 🔄 | **Critical** | Commit message contains "revert" — something broke and had to be rolled back |
| `late_night` | 🌙 | Warning | Committed between 23:00–06:00 — potential crunch/burnout |
| `friday_evening` | 😬 | Warning | Committed after 17:00 on Friday — risky last-minute change |
| `oversized` | ⚠️ | Warning | Single commit changed >500 lines — hard to review |
| `merge_noop` | 🔀 | Warning | Empty merge commit — may indicate branch management issues |

```bash
standup --risk                   # daily standup + risk alerts
standup --weekly --risk          # weekly report + detailed risk section
standup --risk --llm             # LLM incorporates risks into summary
```

Example output with `--risk`:

```
⚠️  Risk Alerts
────────────────────────────────────────
  🔄 [CRITICAL] Revert detected: "Revert fix: resolve auth token leak"
     (api-server @ df35db6f)
  🚨 [CRITICAL] Potentially sensitive file modified: `.env`.
     Verify no secrets were committed. (api-server @ 1ccce03)
  🌙 [23:45] Late-night commit — potential crunch (dashboard @ ab12cd34)
  • 2 critical, 1 warning
```

---

## 🤖 LLM Mode

Works with any OpenAI-compatible API — GPT-4o, Claude (via proxy), Ollama, etc.

```bash
# Set your API key
export OPENAI_API_KEY=sk-...

# Daily standup with AI
standup --llm                               # GPT-4o-mini
standup --llm --model gpt-4o                # GPT-4o

# Weekly report with AI (structured sections)
standup --weekly --llm
standup --weekly --llm --model claude-sonnet-4-6

# AI + risk detection
standup --risk --llm                        # risks included in prompt
standup --weekly --risk --llm               # full combo

# Local model via Ollama
export STANDUP_LLM_URL=http://localhost:11434/v1
export STANDUP_MODEL=llama3.2
standup --llm
```

---

## 📦 Installation

```bash
# Basic (no LLM)
pip install standup-cli

# With LLM support
pip install "standup-cli[llm]"

# Bleeding edge
pip install git+https://github.com/yourname/standup-cli.git
```

**Requirements:** Python 3.10+, Git

---

## 🔧 Complete Usage

```
Usage: standup [OPTIONS]

  Generate a daily standup summary from your git commits.

Options:
  -d, --dir PATH       Root directory to scan (default: .)
  -w, --since INT      Hours to look back (default: 24, or 168 with --weekly)
  --depth INT          Max directory depth for repo discovery (default: 3)
  -m, --markdown       Output in Markdown format
  --llm                Polish with LLM (requires OPENAI_API_KEY)
  --model TEXT         LLM model name (default: gpt-4o-mini)
  --weekly             Generate structured weekly report (groups by day)
  --risk               Scan for risky commits and append alerts
  -a, --author TEXT    Filter commits by author (git log --author pattern)
  --dry-run            List repos found without generating a report
  -o, --output PATH    Write output to file instead of stdout
  -V, --version        Show version
  --help               Show this message
```

### Common Recipes

```bash
# Daily workflow
standup                                        # quick check-in
standup -a "张三"                              # your own commits
standup -m | pbcopy                           # copy to clipboard for Slack

# Weekly workflow
standup --weekly -o weekly-$(date +%Y-%m-%d).md  # save dated weekly
standup --weekly --risk --llm                    # full AI weekly with risks

# Team lead / EM
standup --weekly --risk -d ~/team-repos          # scan entire team's repos

# CI / automation
standup --risk -d . -m -o risk-report.md         # generate risk report

# Pair with cron for automated check-ins
0 9 * * 1 standup --weekly --risk --llm -o ~/standups/latest.md
```

---

## 🧪 Dev

```bash
git clone https://github.com/yourname/standup-cli.git
cd standup-cli
pip install -e ".[llm]"
standup --help
```

---

## 🗺️ Roadmap

See [IDEAS.md](IDEAS.md) for planned features including:
- Slack / 飞书 / 钉钉 direct posting
- Team-wide standup aggregation
- WIP (uncommitted changes) warnings
- Code territory heatmaps
- Roast mode (humorous LLM summaries)

---

## 📄 License

MIT — see [LICENSE](LICENSE).
