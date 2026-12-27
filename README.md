# SmartZoningAI

[![Offline Hook Tests](https://github.com/dr-opoku/smartzoning-ai/actions/workflows/test.yml/badge.svg)](https://github.com/dr-opoku/smartzoning-ai/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE.md)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-brightgreen.svg)](#quick-verification-offline-zero-dependencies)

**Context window optimization for AI coding agents.** SmartZoningAI helps you reduce the instructions and tool definitions loaded at startup, track how much context a session uses and decide when to hand work over to a fresh session.

In a Codex CLI test, a first message of `Hello!` used about 15,600 tokens with the original settings and 3,600 with a leaner setup. That left roughly 12,000 more tokens for the work itself. Results depend on the model, tools and settings.

## Getting started

```bash
git clone https://github.com/dr-opoku/smartzoning-ai.git
cd smartzoning-ai
```

Choose the guide for [Antigravity CLI](antigravity/README.md), [Claude Code](claude/README.md), [Codex CLI](codex/README.md) or [Ollama](ollama/README.md). Each guide explains how to check your current settings before making changes and lets you review every file before copying or wiring it — no opaque auto-installer required.

**Why the hooks are safe to inspect and run:**
- **100% offline & zero dependencies:** Python standard library only; no network calls and no external packages.
- **Fail-open by design:** Any unexpected error exits cleanly without blocking your session or edits.
- **Local-only:** Reads only local session token counts and never transmits prompts, code, or secrets.

---

## Why This Exists: The Smart Zone vs. The Dumb Zone

SmartZoningAI takes its name from a practical way of thinking about a model’s context window. Instructions, tool definitions and conversation history all take up space. Loading less at startup leaves more room for the task.

- **Smart Zone** — the earlier part of a session, when there is usually less competing information.
- **Transition** — the interval between reminders. Check whether the model still follows the instructions and decide what to carry forward.
- **Dumb Zone** — the higher-risk region where the model may overlook details or repeat mistakes.

The reminders track how much context is in use. They cannot measure answer quality. The thresholds are adjustable because performance varies by model and task.

This practical mental model was popularized by **Matt Pocock** at [aihero.dev](https://www.aihero.dev) (see [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding) and [`skills`](https://github.com/mattpocock/skills)). The following studies explore how models use long contexts. Neither establishes the specific reminder thresholds used here.

- **Liu et al., *"Lost in the Middle: How Language Models Use Long Contexts"*** ([arXiv:2307.03172](https://arxiv.org/abs/2307.03172)) — shows that model accuracy forms a U-shaped curve and drops sharply when key facts sit in the middle of a long prompt.
- **Chroma Research, *"Context Rot"*** ([research.trychroma.com/context-rot](https://research.trychroma.com/context-rot)) — demonstrates how increasing input token count steadily degrades reasoning and retrieval quality well before a model's maximum limit.

That is why the hooks in this repository use practical early warnings (starting around **120k tokens** and flagging again at **150k tokens** on large cloud models), rather than waiting until the window is completely full.

### The Hidden Startup Tax

By default, CLI coding tools load a lot of extras before you type your first message — built-in instructions, tool schemas, connectors, and skill lists. That shrinks your smart zone on turn 1:

```text
Default CLI  : [### startup bloat ###][------ remaining smart zone ------| dumb zone ]
Optimized CLI: [# lean #][------------ much larger smart zone -----------| dumb zone ]
```

### Inspect Your Own Window First

Before changing anything, check what your tool is already holding in memory:

- **Antigravity CLI:** run `/context` to inspect active token usage.
- **Claude Code:** run `/context` inside a session.
- **Codex CLI:** run `/status` to see session and context details.
- **Ollama (CLI / API):** run `ollama ps` (or `GET /api/ps`) for the actually allocated `context_length`, and `POST /api/show` for the model's native maximum.

---

## Where This Fits in the Ecosystem

The community has built strong thinking and focused tools around context management:

- **Concepts & definitions:** Matt Pocock's [aihero.dev](https://www.aihero.dev) and [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding) explain *why* context degrades, and his post [How To Kill The Bloat In Claude Code's System Prompt](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt) covers trimming startup overhead.
- **Status bars & visualizers:** Focused community tools help you *see* token usage live — for example [`AGI-is-going-to-arrive/Antigravity-Context-Window-Monitor`](https://github.com/AGI-is-going-to-arrive/Antigravity-Context-Window-Monitor) and [`yuhuan-dev/antigravity-usage-monitor`](https://github.com/yuhuan-dev/antigravity-usage-monitor) for **Antigravity CLI**, and [`Moviw/codex-statusline`](https://github.com/Moviw/codex-statusline) for **Codex CLI** (plus Codex's built-in `/statusline` picker).

**What this repository adds** is a single, repeatable workflow across **four environments**:

1. **Cross-tool parity:** The same three-layer pattern for Antigravity CLI, Claude Code, Codex CLI, and Ollama.
2. **Flow-friendly hooks:** Automatic checks report your remaining space without breaking your focus, fighting `/compact`, or disrupting multi-step tasks.
3. **Measurable & testable:** Every guide records a before/after baseline from the publisher's setup and ships zero-dependency Python unit tests you can run offline.

---

## The Three-Layer Approach

1. **Start small (Startup Optimization):** Remove unused tool schemas, connectors, and auto-loaded skill metadata from turn 1. Because each tool configures startup differently, follow the vendor guide below:
   - **Antigravity CLI:** minimal default agent + skill router ([`antigravity/README.md`](antigravity/README.md)).
   - **Claude Code:** lean settings & permission trims ([`claude/README.md`](claude/README.md); see also Matt Pocock's [bloat-reduction guide](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt)).
   - **Codex CLI:** lean TOML profile ([`codex/README.md`](codex/README.md)).
   - **Ollama (CLI / API):** explicit `num_ctx` and lean `Modelfile` ([`ollama/README.md`](ollama/README.md)).
2. **Stay clean (In-Session Delegation):** Send noisy work — like searching 20 files or reading web pages — to a separate worker subagent so raw output stays out of your main window.
3. **Stop in time (Two-Tier Hook & Handoff):** Use a lightweight automatic check to watch token usage. At **120k tokens**, it gently suggests `/compact` or a fresh-session handoff; at **150k tokens**, it reinforces the reminder.

---

## Measured Results & Vendor Parity

The numbers below come from **my own setup as the repository publisher**. Individual setups differ — you may see a larger or smaller reduction depending on which MCP servers, skills, connectors, and models you enable.

| Environment | Publisher Baseline → Optimized (Turn 1) | Publisher Result | Runnable Hook / Guard | Offline Tests |
| :--- | ---: | ---: | :---: | :---: |
| **[Antigravity CLI](antigravity/README.md)** | `18.8k → 5.7k` TUI (`13,390 → 4,124` headless) | **−70%** | [`antigravity/hooks/context_handoff.py`](antigravity/hooks/context_handoff.py) | [`antigravity/tests/`](antigravity/tests/test_context_handoff.py) |
| **[Claude Code](claude/README.md)** | `32,086 → 13,458` tokens | **−58%** | [`claude/hooks/context_handoff.py`](claude/hooks/context_handoff.py) | [`claude/tests/`](claude/tests/test_context_handoff.py) |
| **[Codex CLI](codex/README.md)** | `~15,600 → ~3,600` tokens | **−77%** | [`codex/hooks/context_soft_handoff.py`](codex/hooks/context_soft_handoff.py) | [`codex/tests/`](codex/tests/test_context_handoff.py) |
| **[Ollama (CLI / API)](ollama/README.md)** | Explicit `num_ctx` (model-class profiles) | **Zero silent truncation*** | [`ollama/ollama_context_guard.py`](ollama/ollama_context_guard.py) | [`ollama/tests/`](ollama/tests/test_ollama_context_guard.py) |

*\*Why Ollama is measured differently:* Unlike cloud CLIs, Ollama does not preload a large hidden system prompt you can shrink by a fixed percentage. Instead, recent Ollama versions silently change `num_ctx` based on server VRAM and drop the start of long prompts when `truncate: true` is active. Setting `num_ctx` explicitly prevents silent truncation and gives you predictable memory use across model classes.

---

## How the Hooks Work (Plain-English Guide)

A **hook** is a small script that your CLI runs automatically after a step or at the end of a turn. Think of it like a **warning light in a car**: it checks how full your token window is and shows a short note when you are getting close to the dumb zone. It does not steer your project or take control away from you.

### What Runs Permanently vs. Only at Thresholds

- **Always running (quietly):** When configured, the hook checks the current token count after each turn. Below 120k tokens, it stays completely silent.
- **Only when a limit is crossed:** At **120k tokens** (first warning) and **150k tokens** (second warning), it prints a short message based on the active mode below.
- **Automatic reset & safety:** Running `/compact` resets the warning automatically. If the hook hits any error, it fails safely and does not block your work. It also rejects empty, outdated, or symlinked handoff files.

### The Four Modes

The three active modes differ mainly in **whether `/compact` is treated as equal to writing a handoff file** and **when the `Stop` hook steps in to check before the turn finishes**:

| Mode | Goal | At 120k tokens | At 150k tokens | `Stop` hook (end of turn)** |
| :--- | :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Keep you choosing between `/compact`, handoff, or continuing. | Soft choice: `/compact`, handoff, or continue. | Stronger reinforcement to `/compact` or write a handoff. | **1 check at 150k+ only** (does not trigger at 120k; never auto-writes a handoff). |
| **`implement-soft`** *(auto during `/implement`\*)* | Protect multi-ticket momentum. | Quiet note: finish and commit the current ticket first, then decide. | Safety note: finish the current commit, then `/compact` or hand off before the next ticket. | **Never blocks** (never stops a turn mid-ticket). |
| **`handoff`** *(optional strict mode)* | Require a written handoff file so work moves to a fresh session. | Notice to finish the current step and write a handoff file. | Final request to write a handoff file. | **1 check starting at 120k** if no valid handoff file exists. |
| **`off`** | Disabled. | Silent. | Silent. | Silent. |

*\*What is `/implement`?* It is a multi-ticket implementation skill/workflow (where the agent works through one ticket at a time and commits each change). When the hook detects `/implement` in the session log, it automatically switches to `implement-soft` so it never breaks flow in the middle of a ticket.

*\*\*What is the `Stop` hook column?* Every time the AI tries to end its turn, the `Stop` hook gets one chance to check whether a reminder should be shown first. In `advisory`, that check only happens once at 150k+ tokens. In `handoff`, it happens once starting at 120k tokens if no handoff file was written yet. In `implement-soft` and `off`, it never blocks the turn from ending.*

### How to Switch Modes

You can switch modes per command, per session, or in your tool's config file using the hook's mode variable (see each vendor folder's `README.md` for the exact name and snippet):

- **Default:** no extra setting needed — `advisory` runs automatically once the hook is registered.
- **Strict handoff:** set the hook mode to `handoff` for sessions where you always want a written handoff file.
- **Temporarily disable:** set the hook mode to `off` without uninstalling anything.

---

## Quick Verification (Offline, Zero Dependencies)

Test all four vendor modules locally with **Python 3.9+** — no AI account, API keys, or config changes needed:

```bash
python3 -B antigravity/tests/test_context_handoff.py && \
python3 -B claude/tests/test_context_handoff.py && \
python3 -B codex/tests/test_context_handoff.py && \
python3 -B ollama/tests/test_ollama_context_guard.py && \
python3 -B tests/test_hook_parity.py
```

---

## Repository Structure

```text
smartzoning-ai/
├── README.md        # Problem framing, science links, results, and plain-English guide
├── LICENSE.md       # MIT License
├── SECURITY.md      # Security model and vulnerability reporting
├── CONTRIBUTING.md  # How to add tool guides, benchmarks, or improvements
├── antigravity/     # Lean minimal+worker agents, skill router, hook, and tests
├── claude/          # Lean settings, two-tier hook, and offline tests
├── codex/           # Lean TOML profile, hook config, two-tier hook, and tests
├── ollama/          # Explicit num_ctx guide, Modelfile template, guard, and tests
└── docs/            # Shared method (startup, delegation, handoff, hook alignment)
```

See [docs/method.md](docs/method.md) for the reusable handoff, delegation, and hook-alignment templates.

---

## Acknowledgments

- **Matt Pocock** — for popularizing the smart-zone / dumb-zone framing, [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding), [`skills`](https://github.com/mattpocock/skills), and [How To Kill The Bloat In Claude Code's System Prompt](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt) at [aihero.dev](https://www.aihero.dev).
- **Research cited** — Nelson F. Liu et al. ([*"Lost in the Middle"*, arXiv:2307.03172](https://arxiv.org/abs/2307.03172)) and Chroma Research ([*"Context Rot"*](https://research.trychroma.com/context-rot)) for the empirical foundation behind long-context degradation.
- **Community tooling** — [`AGI-is-going-to-arrive/Antigravity-Context-Window-Monitor`](https://github.com/AGI-is-going-to-arrive/Antigravity-Context-Window-Monitor), [`yuhuan-dev/antigravity-usage-monitor`](https://github.com/yuhuan-dev/antigravity-usage-monitor), and [`Moviw/codex-statusline`](https://github.com/Moviw/codex-statusline) for practical token-window visibility in daily CLI workflows.

---

## License

This project is licensed under the **MIT License**. See [LICENSE.md](LICENSE.md) for the full text.
