# Token Window Optimization

**Cut AI coding-agent startup bloat by 58–77% and keep long sessions sharp—without fighting `/compact` or interrupting multi-ticket workflows.**

Practical, measured token-window optimization across **Claude Code**, **Antigravity CLI**, and **Codex CLI**, built on three complementary layers:

1. **Start small (Startup Optimization):** Strip unused tool schemas, connectors, and auto-loaded skill metadata from turn 1.
2. **Stay clean (In-Session Delegation):** Offload noisy codebase exploration and web/multimodal reads to a worker subagent so raw output never fills the main window.
3. **Stop in time (Two-Tier, Skill-Aligned Hook & Handoff):** Monitor real transcript token counts with a **Driver vs. Fuel Gauge** hook—offering a soft choice between `/compact` and handoff at **120k tokens**, and a firmer safety net at **150k tokens**.

---

## Measured Results & Vendor Parity

Every CLI room ships the same three deliverables: **lean startup config**, **runnable two-tier hook**, and **offline unit tests**.

| CLI Environment | Baseline → Optimized (Turn 1) | Startup Reduction | Runnable Hook | Offline Tests |
| :--- | ---: | ---: | :---: | :---: |
| **[Claude Code](claude/README.md)** | `32,086 → 13,458` tokens | **−58%** | [`claude/hooks/context_handoff.py`](claude/hooks/context_handoff.py) | [`claude/tests/`](claude/tests/test_context_handoff.py) |
| **[Antigravity CLI](antigravity/README.md)** | `18.8k → 5.7k` TUI (`13,390 → 4,124` headless) | **−70%** | [`antigravity/hooks/context_handoff.py`](antigravity/hooks/context_handoff.py) | [`antigravity/tests/`](antigravity/tests/test_context_handoff.py) |
| **[Codex CLI](codex/README.md)** | `~15,600 → ~3,600` tokens | **−77%** | [`codex/hooks/context_soft_handoff.py`](codex/hooks/context_soft_handoff.py) | [`codex/tests/`](codex/tests/test_context_handoff.py) |

*(Using Gemini chat, API, or an older CLI? See the manual guide in [gemini/README.md](gemini/README.md). Each measurement above is a within-product before/after comparison—see each guide for exact versions and methodology.)*

---

## How the Two-Tier, Skill-Aligned Hook Works

An always-on handoff hook that shouts commands at 120k and blocks `Stop` ends up fighting `/compact` and interrupting `/implement` mid-ticket. All three hooks in this repository follow the **Driver vs. Fuel Gauge** pattern:

| Mode | 120k (Tier 1 — Flexible Zone) | 150k (Tier 2 — Safety Net) | `Stop` Hook |
| :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Gentle choice: `/compact`, handoff, or continue | Firmer reminder to `/compact` or hand off | Checks once at 150k+ only |
| **`implement-soft`** *(auto-detected when `/implement` runs)* | Quiet fuel-gauge note: finish & commit current ticket first, then offer `/compact` vs. handoff at commit boundary | Safety-net note: wrap up current commit, then `/compact` or hand off before starting another ticket | **Never blocks** |
| **`handoff`** *(opt-in strict)* | Finish current step, then write a handoff | Final request to write a handoff | Checks once if no handoff written |
| **`off`** | Silent | Silent | Silent |

Compacting automatically re-arms the hook. All hooks fail open on error and reject empty, stale, or symlinked handoff files.

---

## Verify Everything Offline (Python 3.8+, Zero Dependencies)

Run all three vendor hook test suites locally—no AI account, API keys, or settings changes required:

```bash
python3 -B claude/tests/test_context_handoff.py && \
python3 -B antigravity/tests/test_context_handoff.py && \
python3 -B codex/tests/test_context_handoff.py
```

---

## Repository Structure

```text
token-window-optimizer/
├── README.md        # Overview, measured results, and quick verification
├── LICENSE.md       # Noncommercial Local Use License 1.1.0
├── claude/          # Lean settings, two-tier hook, and offline tests
├── antigravity/     # Lean minimal+worker agents, skill router, hook, and tests
├── codex/           # Lean TOML profile, hook config, two-tier hook, and tests
├── gemini/          # Manual handoff & prompt-trimming guide for Gemini chat/API
└── docs/            # Shared method (handoff, delegation, startup, skill-hook alignment)
```

Read [docs/method.md](docs/method.md) for the shared templates (handoff, delegation, and skill-hook alignment).

---

## Credits & License

- The Claude Code startup-trimming approach builds on Matt Pocock's [How To Kill The Bloat In Claude Code's System Prompt](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt).
- **License:** Source-available under the **[Noncommercial Local Use License 1.1.0](LICENSE.md)** — free to download, study, modify, and run locally for non-commercial purposes; commercial use or redistribution requires separate written permission.
