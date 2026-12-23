# Token Window Optimization in Claude Code

Cut baseline startup context by **58%** (`32,086 → 13,458` tokens) and run a **two-tier, skill-aligned context hook** that never fights `/compact` or interrupts a ticket mid-edit.

## Results Summary

Total input tokens of the first request, as billed, for the prompt `"Reply with OK"` (Claude Code 2.1.357, Claude Opus 5.6, interactive session):

| Setup | Native | Trimmed (`settings.lean.json`) | Change |
| :--- | ---: | ---: | ---: |
| No customizations | 32,086 | 13,458 | **−58%** |
| With `CLAUDE.md`, skills, and connectors | 35,855 | 17,187 | **−52%** |

With the first checkpoint at 120,000 tokens, a native start leaves ~88,000 tokens for work, while the trimmed start leaves ~106,500 tokens (**+21% more working room**).

---

## 1. Start Small (`settings.lean.json`)

Try the trimmed startup with zero permanent changes:

```bash
claude --settings ./settings.lean.json
```

| Setting | What it turns off |
| :--- | :--- |
| `enableArtifact: false` | Publishing pages as artifacts (~−11,000 tokens) |
| `disableBundledSkills: true` | Built-in skills such as `/code-review` and `/loop`; your own skills stay (~−2,900 tokens when combined with artifacts off) |
| `disableWorkflows: true` | Multi-agent workflows (~−2,000 tokens) |
| `disableClaudeAiConnectors: true` | Connectors from claude.ai such as Gmail or Drive (~−3,000 tokens) |
| `permissions.deny` | `ReportFindings` and `ScheduleWakeup` |

To undo, simply restart without `--settings`.

---

## 2. Two-Tier, Skill-Aligned Context Hook (`hooks/context_handoff.py`)

Rather than shouting handoff commands at 120k and blocking `/compact`, the hook follows the **Driver vs. Fuel Gauge** pattern:

| Mode | 120k (Tier 1 — Flexible Zone) | 150k (Tier 2 — Safety Net) | `Stop` Hook |
| :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Gentle choice: `/compact`, handoff, or continue | Firmer recommendation to `/compact` or hand off | Only checks once at 150k+ |
| **`implement-soft`** *(auto-detected when `/implement` runs)* | Quiet note: finish & commit current ticket first, then offer `/compact` vs. handoff at commit boundary | Safety-net note: wrap up current commit, then `/compact` or hand off before next ticket | **Never blocks** |
| **`handoff`** *(opt-in strict)* | Finish current step, then write a handoff | Final request to write a handoff | Checks once if no handoff written |
| **`off`** | Silent | Silent | Silent |

Compacting (`SessionStart` with `source: compact`, or context dropping below 80% of Tier 1) automatically re-arms the hook.

### Install the hook

```bash
mkdir -p ~/.claude/hooks
cp hooks/context_handoff.py ~/.claude/hooks/
```

Merge `settings.handoff.json` (and `settings.lean.json` if desired) into `~/.claude/settings.json` and restart Claude Code.

### Verify locally (no API calls needed)

```bash
python3 -B tests/test_context_handoff.py
```

Or smoke-test live with a low threshold:

```bash
CLAUDE_HANDOFF_NOTICE=1000 claude
```

### Configuration variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CLAUDE_HANDOFF_MODE` | `advisory` *(or auto `implement-soft`)* | `advisory`, `implement-soft`, `handoff`, or `off` |
| `CLAUDE_HANDOFF_NOTICE` | `120000` | Tier 1 flexible checkpoint |
| `CLAUDE_HANDOFF_FINAL` | `NOTICE + 30000` (`150000`) | Tier 2 safety-net reminder |
| `CLAUDE_HANDOFF_DIR` | `~/claude-handoffs` | Handoff destination folder |
| `CLAUDE_HANDOFF_FORMAT` | *(none)* | Optional custom handoff template path |
| `CLAUDE_HANDOFF_OVERRIDE` | *(unset)* | Set to `1` to disable for one session |

---

## 3. Reliable Handoff Workflow

When you choose a handoff (at a clean commit boundary or 150k safety net), Claude writes a structured note to `~/claude-handoffs/handoff-<timestamp>/HANDOFF.md` and returns the path plus a copyable restart prompt for a fresh session. See [docs/method.md](../docs/method.md) for the shared handoff and delegation templates.

## Credits

The startup trimming method builds on Matt Pocock's [How To Kill The Bloat In Claude Code's System Prompt](https://www.aihero.dev/how-to-kill-the-bloat-in-claude-codes-system-prompt).
