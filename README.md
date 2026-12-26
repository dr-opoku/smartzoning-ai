# Token Window Optimization

**Cut AI coding-agent startup bloat by 58–77% and keep long sessions in the smart zone—without fighting `/compact` or interrupting multi-ticket workflows.**

*Lean startup configs, two-tier skill-aligned hooks, and offline unit tests for **Claude Code**, **Antigravity CLI**, and **Codex CLI**.*

---

## Why This Exists: The Smart Zone vs. The Dumb Zone

Every AI coding session runs inside a **token window** (the model's working memory). Even when a vendor advertises a 200k–1M+ token limit, reasoning quality does not remain stable from start to finish:

- **The Smart Zone:** Early in the window, attention is sharp. The model tracks instructions, remembers constraints, and makes fewer mistakes.
- **The Dumb Zone:** As the window fills with old logs, unused tool schemas, and long chat history, attention spreads thin. There is no error message—the model simply drifts, repeats mistakes, or ignores earlier rules, for example.

This practical framing comes from **Matt Pocock** at [aihero.dev](https://www.aihero.dev) (and his [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding) repository, alongside popular skills such as [`grill-me`](https://github.com/mattpocock/skills)).

### The Hidden Startup Tax

By default, leading LLMs and CLI agents are built as general-purpose assistants. Vendors pack a lot of capability into the startup prompt—tool schemas, connectors, built-in instructions, and skill lists—before you type a single word.

In day-to-day command-line work, you rarely need most of those preloaded extras. Leaving them in means your context window starts partially full on turn 1 and hits the dumb zone noticeably sooner:

```text
Default CLI  : [### startup bloat ###][------ remaining smart zone ------| dumb zone ]
Optimized CLI: [# lean #][------------ much larger smart zone -----------| dumb zone ]
```

Trimming what you do not need—and managing growth as a session runs—keeps more of your working memory in the smart zone for actual work.

---

## Where This Fits in the Ecosystem

The community has already produced great thinking and single-purpose tools around context engineering:

- **Concepts & definitions** explain *why* context degrades (e.g., Matt Pocock's [aihero.dev](https://www.aihero.dev) and [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding), plus community work on context engineering).
- **Status bars & plugins** visualize token usage or trim a single vendor's setup.

**What this repository adds** is a practical, reproducible bridge from concept to daily workflow across **three CLI agents at once**:

1. **Vendor parity:** The same three-layer pattern—**lean startup**, **noisy-task delegation**, and **two-tier hook + handoff**—for Claude Code, Antigravity CLI, and Codex CLI.
2. **Skill-aligned hooks (Driver vs. Fuel Gauge):** Instead of shouting commands that override `/compact` or interrupt multi-ticket runs, the hook reports fuel level while your workflow skill stays in control.
3. **Measurable & testable:** Every guide records a within-product before/after turn-1 baseline and ships zero-dependency Python unit tests you can run offline.

---

## The Three-Layer Approach

1. **Start small (Startup Optimization):** Strip unused tool schemas, connectors, and auto-loaded skill metadata from turn 1.
2. **Stay clean (In-Session Delegation):** Route noisy tasks—like searching 20 files or reading web pages—to a separate worker subagent so raw output never crowds your main window.
3. **Stop in time (Two-Tier Hook & Handoff):** Track real token usage automatically. At **120k tokens**, get a gentle nudge to `/compact` or hand off to a fresh session; at **150k tokens**, get a firmer safety-net reminder.

---

## Measured Results & Vendor Parity

| CLI Environment | Baseline → Optimized (Turn 1) | Startup Reduction | Runnable Hook | Offline Tests |
| :--- | ---: | ---: | :---: | :---: |
| **[Claude Code](claude/README.md)** | `32,086 → 13,458` tokens | **−58%** | [`claude/hooks/context_handoff.py`](claude/hooks/context_handoff.py) | [`claude/tests/`](claude/tests/test_context_handoff.py) |
| **[Antigravity CLI](antigravity/README.md)** | `18.8k → 5.7k` TUI (`13,390 → 4,124` headless) | **−70%** | [`antigravity/hooks/context_handoff.py`](antigravity/hooks/context_handoff.py) | [`antigravity/tests/`](antigravity/tests/test_context_handoff.py) |
| **[Codex CLI](codex/README.md)** | `~15,600 → ~3,600` tokens | **−77%** | [`codex/hooks/context_soft_handoff.py`](codex/hooks/context_soft_handoff.py) | [`codex/tests/`](codex/tests/test_context_handoff.py) |
| **[Ollama](ollama/README.md)** | `explicit num_ctx` (model-class profiles) | `zero silent truncation` | [`ollama/ollama_context_guard.py`](ollama/ollama_context_guard.py) | [`ollama/tests/`](ollama/tests/test_ollama_context_guard.py) |

*(Each measurement is a within-product before/after comparison; see each guide for exact versions and methodology.)*

---

## Driver vs. Fuel Gauge: Keeping Hooks Helpful

A common pitfall with context hooks is making them too aggressive: a hook that forces a handoff at 120k overrides `/compact` and breaks multi-step workflows mid-task. All three hooks here separate responsibilities into four explicit modes:

| Mode | 120k (Tier 1 — Flexible Zone) | 150k (Tier 2 — Safety Net) | `Stop` Hook |
| :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Soft choice: `/compact`, handoff, or continue | Firmer reminder to `/compact` or hand off | Checks once at 150k+ only |
| **`implement-soft`** *(auto-detected when `/implement` runs)* | Quiet note: finish & commit the current ticket first, then choose `/compact` vs. handoff | Safety-net note: finish current commit, then `/compact` or hand off before the next ticket | **Never blocks** |
| **`handoff`** *(opt-in strict)* | Finish current step, then write a handoff | Final request to write a handoff | Checks once if no handoff written |
| **`off`** | Silent | Silent | Silent |

Compacting automatically resets the hook. Every hook fails open on errors and rejects empty, stale, or symlinked handoff files.

---

## Quick Verification (Offline, Zero Dependencies)

Test all three vendor hooks locally with **Python 3.8+**—no AI account, API keys, or config changes needed:

```bash
python3 -B claude/tests/test_context_handoff.py && \
python3 -B antigravity/tests/test_context_handoff.py && \
python3 -B codex/tests/test_context_handoff.py && \
python3 -B ollama/tests/test_ollama_context_guard.py
```

---

## Repository Structure

```text
token-window-optimizer/
├── README.md        # Problem framing, ecosystem context, results, and verification
├── LICENSE.md       # Noncommercial Local Use License 1.1.0
├── claude/          # Lean settings, two-tier hook, and offline tests
├── antigravity/     # Lean minimal+worker agents, skill router, hook, and tests
├── codex/           # Lean TOML profile, hook config, two-tier hook, and tests
├── ollama/          # Explicit num_ctx guide, Modelfile template, guard, and tests
├── gemini/          # Manual handoff & prompt-trimming notes for Gemini chat/API
└── docs/            # Shared method (startup, delegation, handoff, skill-hook alignment)
```

See [docs/method.md](docs/method.md) for the reusable handoff, delegation, and skill-hook alignment templates.

---

## Acknowledgments & License

- **Prior Art & Credit:** The smart-zone / dumb-zone mental model and the Claude Code startup-trimming foundation build on **Matt Pocock's** work at [aihero.dev](https://www.aihero.dev), including [`dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding), [`skills`](https://github.com/mattpocock/skills), and [How To Kill The Bloat In Claude Code's System Prompt](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt).
- **License:** Source-available under the **[Noncommercial Local Use License 1.1.0](LICENSE.md)** — free to download, study, modify, and run locally for non-commercial purposes. Commercial use or redistribution requires separate written permission.
