# SmartZoningAI — shared context management method

Every environment in this repository ([Antigravity](../antigravity/README.md), [Claude](../claude/README.md), [Codex](../codex/README.md), and [Ollama](../ollama/README.md)) builds on the same four practical techniques. *(For legacy Gemini CLI / chat / API notes: Google is [moving Gemini CLI to Antigravity](https://geminicli.com/); use the handoff template below directly in any chat or API request.)*

## 1. Startup Optimization

1. **Measure a clean baseline.** Start a fresh session with a fixed tiny prompt (e.g., `"Say ok"` or `"Hello!"`) and record first-turn input tokens.
2. **Change one layer at a time.** Turn off unused connectors, workflows, or auto-loaded skill metadata; move heavy tool schemas to a worker subagent where supported.
3. **Verify capability retention.** Confirm the agent can still discover moved skills (via a lightweight router or index) and complete a real edit.
4. **Re-measure.** Compare before and after using the same model, CLI version, and mode. Keep interactive and headless numbers separate.

## 2. In-Session Delegation

Use delegation when the original session stays in charge, but a noisy investigation (reading 20 files, web search, or inspecting PDFs/images) would bloat the main context window.

```text
Investigate [one question] using [bounded material]. Do not make changes.
Return the answer, the supporting evidence, any uncertainty, and the
smallest check that could disprove it. Omit unrelated logs.
```

## 3. Driver vs. Fuel Gauge (Aligning Skills and Hooks)

When running a multi-ticket workflow such as `/implement`, an always-on handoff hook can interrupt mid-ticket and override `/compact`. Keep responsibilities separated:

- **Skill (Driver):** Owns workflow checkpoints. Add a rule between tickets: *after committing and reviewing the current ticket, if the hook has flagged 120k+ tokens, pause and offer a soft choice between `/compact` (continue to the next ticket), writing a handoff (fresh session), or continuing as-is.*
- **Hook (Fuel Gauge):** Measures real transcript token usage and respects the active mode:
  - **120k (Tier 1 — Flexible Zone):** Gentle advisory notice offering `/compact` vs. handoff; **never blocks `Stop`**.
  - **150k (Tier 2 — Safety Net):** Firmer reminder if the session kept growing without compacting or handing off.

## 4. Reliable Cross-Session Handoff

Use a handoff when a fresh session should take over completely. Save notes in a private folder outside the published repository.

### Ask the current session to write the handoff

```text
Write a short handoff for a fresh session. Include the UTC time and remind
the reader to verify current workspace state before editing.

Goal and observable completion check:
Current state and what was verified:
Decisions to preserve and why:
Scope limits and changes to avoid:
Failed attempts, blockers, and open questions:
Exact first action to take:

Remove secrets and personal data. Save to [private path], read it back to
verify it, and return the absolute path plus a copyable restart prompt.
```

### Resume in a fresh session

```text
Read [handoff-path] and check its claims against the current workspace.
Identify the decisions you must preserve. If a necessary fact is missing
or has changed, flag it before acting. Otherwise take the first step,
stay within scope, and verify the outcome.
```
