# SmartZoningAI for Antigravity CLI (`agy`)

A practical, empirically verified guide to preserving context window quality in Antigravity CLI across three complementary layers:

1. **Start small (startup prompt optimization):** Cut baseline startup context by **70%** (`18.8k → 5.7k` tokens) without losing capabilities.
2. **Stay clean mid-session (in-session delegation):** Offload heavy exploration, web search, and multimodal reads to an isolated `worker` subagent so raw tool output never bloats the main conversation window.
3. **Stop in time (cross-session handoff):** Write a structured, verified handoff note before context degrades and continue in a fresh session — manually or with automated threshold reminders via `.agents/hooks.json`.

---

## Results Summary

All interactive measurements were taken via `/context` on turn 1 of a fresh session (512k context window, same workspace and installed skills):

| Category | Default `agy` | Step 1: 4-Tool Agent | Final: Lean Main + `worker` + Skill Router | Total Reduction |
| :--- | ---: | ---: | ---: | ---: |
| **System prompt** | `4.4k` | `2.2k` | **`2.2k`** | −50% |
| **System tools** | `11.0k` | `5.3k` | **`2.7k`** | −75% |
| **Skills** | `2.7k` | `1.7k` | **`302`** | −89% |
| **Subagents** | `606` | `0` | **`385`** | −36% |
| **Total (Interactive TUI)** | **18.8k (3.7%)** | **9.4k (1.8%)** | **5.7k (1.1%)** | **−13.1k (−70%)** |

Non-interactive print-mode verification (`agy --output-format json -p "Say ok"`):

| Configuration | `input_tokens` | Delta vs. Default |
| :--- | ---: | ---: |
| Default `agy` | `13,390` | — |
| 4-tool agent (`read_file`, `write_file`, `edit_file`, `run_command`) | `6,864` | −48.7% |
| `run_command` + `invoke_subagent` (before skill trimming) | `4,499` | −66.4% |
| `run_command` + `edit_file` + `invoke_subagent` (before skill trimming) | `5,104` | −61.9% |
| **Final (`run_command`, `edit_file`, `invoke_subagent` + `worker` + skill router)** | **`4,124`** | **−69.2%** |

---

## Part 1: Cross-Session Handoff (Passing a Task to a Fresh Session)

Even with a lean startup and subagent delegation, long tasks accumulate context until reasoning quality drops. A **handoff** pauses at a clean checkpoint while there is still room in the window, captures the essential state in a short file, and resumes in a brand-new session without replaying the old conversation.

### Manual handoff

Pause at a natural breakpoint (for example, around 120,000–150,000 tokens as shown by `/context`), choose a private location outside the published repository (e.g., `~/agy-handoffs/`), and ask the current session to write the note:

```text
Write a handoff for a fresh session. Include the time in UTC and remind
the reader to verify anything that may have changed.

State the goal and the test for completion. Separate verified results
from assumptions. Record decisions, their reasons, failed attempts, and
scope limits. List unfinished work, blockers, relevant file paths, and
the exact first action to take. Omit raw logs, secrets, personal
details, and history already captured elsewhere.

Save the note to a unique filename in ~/agy-handoffs/. Read it back to
verify it, then return its path and a short restart prompt.
```

Then start a fresh session (`agy --agent minimal`) and resume from the note:

```text
Read [handoff-path]. Verify the current workspace state against the
reported findings before editing. If everything matches, continue within
the recorded scope and run the completion checks. Report any
discrepancy first.
```

*(Tip: You can also launch the new session directly from the terminal with `agy --agent minimal -i "Read <handoff-path> and continue."`, or programmatically create a fresh conversation with an initial prompt via Antigravity's local `ConversationService/CreateConversation` HTTP API.)*

### Automating two-tier, skill-aligned reminders (`hooks/context_handoff.py`)

Rather than relying on the model to notice how full its context is — or letting an always-on hook fight `/compact` and interrupt `/implement` mid-ticket — this guide ships a runnable Python hook ([`hooks/context_handoff.py`](./hooks/context_handoff.py)), config ([`examples/.agents/hooks.json`](./examples/.agents/hooks.json)), and offline tests ([`tests/test_context_handoff.py`](./tests/test_context_handoff.py)).

| Mode | 120k (Tier 1 — Flexible Zone) | 150k (Tier 2 — Safety Net) | `Stop` Hook |
| :--- | :--- | :--- | :--- |
| **`advisory`** *(default)* | Gentle choice: `/compact`, handoff, or continue | Firmer recommendation to `/compact` or hand off | Only checks once at 150k+ |
| **`implement-soft`** *(auto-detected when `/implement` runs)* | Quiet note: finish & commit current ticket first, then offer `/compact` vs. handoff at commit boundary | Safety-net note: wrap up current commit, then `/compact` or hand off before next ticket | **Never blocks** |
| **`handoff`** *(opt-in strict)* | Finish current step, then write a handoff | Final request to write a handoff | Checks once if no handoff written |
| **`off`** | Silent | Silent | Silent |

**Install the hook:**

```bash
mkdir -p ~/.gemini/config/hooks
cp hooks/context_handoff.py ~/.gemini/config/hooks/
cp examples/.agents/hooks.json .agents/hooks.json
```

**Verify offline (no API calls needed):**

```bash
python3 -B tests/test_context_handoff.py
```

Key implementation properties:
- **Works even on long single turns:** Checks token thresholds on `PreInvocation` and deduplicates per tier via a locked state file so each level fires only once.
- **Verifies writes, not reads:** Rejects empty files, stale files, and symlinks; only a fresh non-empty regular file at the reserved handoff path silences reminders.
- **Fails open:** Any error exits cleanly so work is never blocked.
- **Configurable via environment variables:** `AGY_HANDOFF_MODE`, `AGY_HANDOFF_NOTICE` (`120000`), `AGY_HANDOFF_FINAL` (`150000`), `AGY_HANDOFF_DIR` (`~/agy-handoffs`), `AGY_HANDOFF_OVERRIDE=1`.

---

## Part 2: In-Session Delegation (Keeping the Main Window Clean)

While **handoff** moves work *between* sessions, **delegation** keeps the *current* session clean by isolating noisy work inside a child subagent.

### The Context Paradox

Startup tokens are **static and prompt-cached** across turns, making them the cheapest tokens in a session. If you disable subagents just to save startup tokens, a single broad codebase exploration or web research task will dump **30k–100k uncached tokens** of raw file contents and command output into your main thread — wiping out your startup savings 5–10× over and pushing you toward a handoff prematurely.

### The Lean Main + Full-Capability `worker` Pattern

Move heavy tools across a subagent boundary instead of removing them:

1. **Main agent (`minimal`)** stays lean (~5.7k startup) and owns conversation state, decisions, and targeted edits.
2. **Helper subagent (`worker`)** carries the full heavy toolset (`read_file`, `write_file`, `edit_file`, `run_command`, `search_web`) with `mainAgent: false`, `subagent: true`.
   - **Important behavior:** Custom main agents do not automatically inherit built-in subagents — they only see custom subagents defined in `.agents/agents/`. Defining `worker.md` restores web search, multimodal reading, and isolated research for only **~385 tokens** in the main agent's startup context.

```text
User prompt
   │
   ▼
[ Main Agent: minimal (~5.7k startup) ]
   ├── Small text read / test / git / surgical edit ──► handled directly
   └── Heavy task (web search, PDF/image read, broad repo survey)
          │
          │  invoke_subagent(TypeName="worker", Prompt=<focused brief>)
          ▼
     [ Subagent: worker (isolated fresh context window) ]
          │  Reads 20 files, searches web, inspects PDFs/images
          │  (all raw tool noise stays inside worker's context)
          │
          │  Returns concise, actionable summary only
          ▼
[ Main Agent: minimal ]
   └── Absorbs ~500-token summary instead of 50k raw tokens
```

---

## Part 3: Optimizing the Startup Prompt (`18.8k → 5.7k`)

### Why default startup context is ~18.8k tokens

In a default `agy` session, four buckets make up the baseline before your first real prompt:

- **System tools (`11.0k`)**: JSON schemas for every built-in tool (file I/O, multimodal reading, shell, task management, subagents, workflows, swarm, scheduling, web search, interactive prompts).
- **System prompt (`4.4k`)**: Core harness instructions, sandbox rules, and guidance for every enabled feature.
- **Skills (`2.7k`)**: Progressive-disclosure metadata (name + description) for auto-loaded built-in, global, and workspace skills.
- **Subagents (`606`)**: Metadata for built-in subagents.

### Step 1: Restrict tools via a custom agent (`18.8k → 9.4k`)

Define a custom agent in `.agents/agents/minimal.md` (workspace-level) or `~/.gemini/config/agents/minimal.md` (global) with `mainAgent: true` and an explicit `tools:` whitelist.

**Key finding:** Listing `tools:` in custom agent frontmatter genuinely strips omitted tool schemas from the request — it does not merely gate permissions. Antigravity also removes the corresponding feature sections from the system prompt (`4.4k → 2.2k`), avoiding instruction/tool drift.

### Step 2: Move heavy schemas to `worker` (`5.3k → 2.7k` in System tools)

Even with only 4 tools (`read_file`, `write_file`, `edit_file`, `run_command`), `System tools` remains `5.3k` because:

- `read_file` carries large schemas for multimodal options (images, PDFs, spreadsheets, audio, video).
- `write_file` adds another ~0.6k schema.
- `run_command` automatically bundles `manage_task` for backgrounded processes.

Replacing `read_file` and `write_file` on the main agent with `invoke_subagent` leaves the main agent with:

- `run_command` (+ auto-bundled `manage_task`) for reading text files, searching (`rg`, `grep`), file creation, git, tests, and CLIs.
- `edit_file` (+605 tokens) for reliable surgical inline edits. *(Optional — omit if you want to drop another ~0.6k tokens.)*
- `invoke_subagent` for delegating heavy/specialized operations to `worker`.

### Step 3: Trim auto-loaded skills without deleting them (`1.7k → 302 tokens`)

**Key finding:** Putting a `skills: [...]` list in a custom agent's frontmatter does **not** filter out workspace skills. Antigravity auto-loads every skill in `.agents/skills/` unless the skill itself opts out.

The native mechanism to exclude a skill from startup context is adding `disable-model-invocation: true` to its `SKILL.md` YAML frontmatter:

```yaml
---
name: example-skill
description: Specialized workflow invoked on demand.
disable-model-invocation: true
---
```

What this does:
- **0 tokens** consumed at startup (metadata is omitted from the system prompt).
- **100% still invokable** by the user via `/example-skill`.
- Keeps your skill library intact in `.agents/skills/` (no broken team discovery or package updates).

To preserve discoverability, keep **one** lightweight router skill auto-loaded (without `disable-model-invocation: true`) that maps situations to available skills, alongside any global skill-discovery tool you rely on.

---

## Reproducible Setup

Copy the two example files from [`examples/.agents/agents/`](./examples/.agents/agents/) into your workspace's `.agents/agents/` directory (or `~/.gemini/config/agents/` to make them available globally).

### 1. Main agent: `.agents/agents/minimal.md`

```markdown
---
name: minimal
description: Lean main coding agent with shell, surgical edits, and subagent delegation.
mainAgent: true
subagent: false
tools:
  - run_command
  - edit_file
  - invoke_subagent
---

You are a concise coding assistant. Use `run_command` for reading text files, searching, git, and tests, and `edit_file` for edits. Delegate web search, multimodal file reading (images/PDFs/spreadsheets/audio/video), or broad codebase exploration to the `worker` subagent via `invoke_subagent`.
```

### 2. Helper subagent: `.agents/agents/worker.md`

```markdown
---
name: worker
description: Full-capability helper subagent with web search, multimodal file reading (images, PDFs, spreadsheets, audio, video), and file/shell tools for isolated research or heavy tasks.
mainAgent: false
subagent: true
tools:
  - read_file
  - write_file
  - edit_file
  - run_command
  - search_web
---

You are a focused helper subagent. Complete the delegated task thoroughly and return a concise, actionable summary to the parent agent.
```

### 3. Trim auto-loaded skills (optional)

For workspace skills in `.agents/skills/*/SKILL.md` that you only want triggered explicitly via `/skill-name`, add `disable-model-invocation: true` to their YAML frontmatter, leaving only your skill router (if you use one) auto-loaded.

### 4. Launch and verify

Verify agent discovery:
```bash
agy agents
```

Measure print-mode startup tokens:
```bash
agy --agent minimal --output-format json -p "Say ok"
```

Verify interactive TUI breakdown:
```bash
agy --agent minimal
```
Then run `/context` inside the session.

Optional shell alias for daily use:
```bash
alias agym='agy --agent minimal'
```

---

## Tradeoffs & Summary Rules

| Dimension | Default `agy` (`18.8k`) | Lean `minimal` + `worker` (`5.7k`) |
| :--- | :--- | :--- |
| **Short 1–5 turn tasks & `agy -p` scripts** | Higher unamortized startup overhead | **Faster, cheaper, cleaner baseline** |
| **Multi-turn repo work** | Built-in subagents & auto-triggered skills out of the box | **Strong** — `worker` delegation keeps context isolated; handoff resets cleanly across sessions |
| **Automatic skill recall** | High — every auto-loaded skill's trigger is visible on turn 1 | Lower — relies on `/skill-name` or your router skill |
| **Web search / multimodal reads** | Direct (0 delegation latency) | 1 extra delegation turn via `worker` (keeps main context clean) |
| **MCP servers** | Added to startup if enabled | Keep disabled unless needed; prefer CLI tools via `run_command` |

1. **Always measure before optimizing** — use `/context` and `agy --output-format json -p` to verify actual token deltas.
2. **Use delegation within a session, handoff between sessions** — `worker` prevents mid-session bloat; a verified handoff note lets you reset cleanly into a fresh session before context degrades.
3. **Use `disable-model-invocation: true` instead of deleting skills** — 0 startup tokens while keeping `/skill-name` intact.
4. **Keep MCP servers lean** — every enabled MCP server injects its full tool schemas into startup; prefer standard CLIs via `run_command` where possible.
