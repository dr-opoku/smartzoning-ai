# Token Window Optimization in Codex CLI

Cut baseline startup context by **77%** (`15,600 → 3,600` tokens) with a lean profile, and run a **two-tier, skill-aligned context hook** that never fights compaction or interrupts a ticket mid-edit.

## Results Summary

First-turn input tokens for the greeting `"Hello!"` (measured via `payload.info.last_token_usage.input_tokens`, counting cached input once):

| Profile | First-Turn Input Tokens | Change |
| :--- | ---: | ---: |
| Standard Codex profile | ~15,600 | — |
| Lean profile (`lean.config.toml` + trimmed guidance) | ~3,600 | **−77%** |

---

## 1. Start Small (`lean.config.toml`)

A minimal starter profile is included in [`lean.config.toml`](./lean.config.toml):

```toml
[profiles.lean.skills]
include_instructions = false
```

1. Measure your baseline first-turn input with `codex debug prompt-input 'Hello!'` and check `last_token_usage.input_tokens` in your session log.
2. Add the profile from `lean.config.toml` to your Codex configuration and compare with `codex --profile lean debug prompt-input 'Hello!'`.
3. Keep short lookup directions in `AGENTS.md` so Codex can retrieve specialized procedures on demand without loading them on turn 1.
4. To undo, simply run plain `codex` without `--profile lean`.

---

## 2. Two-Tier, Skill-Aligned Context Hook (`hooks/context_soft_handoff.py`)

This guide ships a runnable Python hook ([`hooks/context_soft_handoff.py`](./hooks/context_soft_handoff.py)), example hook wiring ([`hooks.example.json`](./hooks.example.json)), and offline tests ([`tests/test_context_handoff.py`](./tests/test_context_handoff.py)).

| Mode | 120k (Tier 1 — Flexible Zone) | 150k (Tier 2 — Safety Net) | `Stop` Hook |
| :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Gentle choice: compact, handoff, or continue | Firmer recommendation to compact or hand off | Only checks once at 150k+ |
| **`implement-soft`** *(auto-detected when `/implement` runs)* | Quiet note: finish & commit current ticket first, then offer compact vs. handoff at commit boundary | Safety-net note: wrap up current commit, then compact or hand off before next ticket | **Never blocks** |
| **`handoff`** *(opt-in strict)* | Finish current step, then write a handoff | Final request to write a handoff | Checks once if no handoff written |
| **`off`** | Silent | Silent | Silent |

### Install the hook

You can wire `PreToolUse`, `PostToolUse`, `Stop`, and `PostCompact` in `~/.codex/hooks.json` (see [`hooks.example.json`](./hooks.example.json)) in either of two ways:

- **Option A — Point directly at your cloned repo (no copy needed):**
  Replace `~/.codex/hooks/context_soft_handoff.py` in `hooks.json` with the absolute path to your local clone (for example, `python3 /path/to/token-window-optimizer/codex/hooks/context_soft_handoff.py`). Any updates you pull or edit in the repo take effect immediately.
- **Option B — Copy into `~/.codex/hooks/` (isolated from repo edits):**
  ```bash
  mkdir -p ~/.codex/hooks
  cp hooks/context_soft_handoff.py ~/.codex/hooks/
  ```
  Then use the `python3 ~/.codex/hooks/context_soft_handoff.py` command shown in [`hooks.example.json`](./hooks.example.json).

### Verify offline (no API calls needed)

```bash
python3 -B tests/test_context_handoff.py
```

### Configuration variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CODEX_HANDOFF_MODE` | `advisory` *(or auto `implement-soft`)* | `advisory`, `implement-soft`, `handoff`, or `off` |
| `CODEX_HANDOFF_NOTICE` | `120000` | Tier 1 flexible checkpoint |
| `CODEX_HANDOFF_FINAL` | `NOTICE + 30000` (`150000`) | Tier 2 safety-net reminder |
| `CODEX_HANDOFF_DIR` | `~/codex-handoffs` | Handoff destination folder |
| `CODEX_HANDOFF_FORMAT` | *(none)* | Optional custom handoff template path |
| `CODEX_HANDOFF_OVERRIDE` | *(unset)* | Set to `1` to disable for one session |

Key safeguards:
- Reads `last_token_usage.input_tokens` (never cumulative totals).
- Resets automatically on `PostCompact` or when context drops below 80% of Tier 1.
- Rejects empty files, stale files, and symlinks; fails open on any error.

---

## 3. Reliable Handoff Workflow

At a clean commit boundary or 150k safety net, ask Codex to write a concise note to `~/codex-handoffs/handoff-<timestamp>/HANDOFF.md` and return a copyable restart prompt for a fresh session. See [docs/method.md](../docs/method.md) for the shared handoff and delegation templates.
