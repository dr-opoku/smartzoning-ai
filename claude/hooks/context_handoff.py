#!/usr/bin/env python3
# Copyright (c) 2026 Dr. Daniel A. Opoku (https://github.com/dr-opoku/token-window-optimization)
# SPDX-License-Identifier: MIT
"""Claude Code hook: two-tier, skill-aligned context window monitor.

Register for PreToolUse (*), PostToolUse (Write|Edit|Bash), Stop and SessionStart (compact).
Size = input + cache_read + cache_creation tokens of the newest main-session reply in the transcript.

Two-tier thresholds (default):
  NOTICE  120000        advisory nudge: offer /compact vs. handoff (no Stop block)
  FINAL   NOTICE+30000  safety-net reminder at 150,000 if still not compacted or handed off

Modes (CLAUDE_HANDOFF_MODE or ~/.claude/hooks/state/<session_id>.mode):
  advisory        (default) 120k soft choice (/compact vs. handoff), 150k safety net + 1 Stop check
  implement-soft  (auto-detected when /implement is used) Driver vs. Fuel Gauge: never interrupt
                  mid-ticket and never block Stop; prompt for /compact vs. handoff at commit boundary
  handoff         strict handoff focus: 120k notice, 150k final request + 1 Stop block from 120k
  off             disabled

It never blocks a tool call. Compaction re-arms everything. Subagents are ignored.
Any error fails open so Claude carries on. Needs Python 3.8+ on Linux, macOS or WSL.

Switch off for one session:
  touch ~/.claude/hooks/state/<session_id>.override
  CLAUDE_HANDOFF_OVERRIDE=1 claude

Environment variables, all optional:
  CLAUDE_HANDOFF_MODE       advisory (default), implement-soft, handoff, or off
  CLAUDE_HANDOFF_NOTICE     first threshold in tokens (default 120000)
  CLAUDE_HANDOFF_FINAL      second threshold in tokens (default NOTICE + 30000 = 150000)
  CLAUDE_HANDOFF_DIR        where handoffs go (default ~/claude-handoffs)
  CLAUDE_HANDOFF_FORMAT     path to a Markdown file describing your own handoff format
  CLAUDE_HANDOFF_STATE_DIR  default ~/.claude/hooks/state
"""
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import time


def folder(name, default):
    return os.path.abspath(os.path.expanduser(os.environ.get(f"CLAUDE_HANDOFF_{name}") or default))


FORMAT = os.environ.get("CLAUDE_HANDOFF_FORMAT") and folder("FORMAT", "")
HANDOFF_DIR = folder("DIR", "~/claude-handoffs")  # not /tmp: handoffs should survive a reboot
STATE_DIR = folder("STATE_DIR", "~/.claude/hooks/state")
MAX_SCAN = 64 * 1024 * 1024  # give up (fail open) if no reading is found in the last 64 MB
USAGE = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
VALID_MODES = ("advisory", "implement-soft", "handoff", "off")
IMPLEMENT_PATTERN = re.compile(rb"(?:/implement(?:-[a-z0-9-]+)?\b|\"skill\"\s*:\s*\"implement(?:-[a-z0-9-]+)?\")")


def limit(name, default):
    try:
        value = int(os.environ.get(f"CLAUDE_HANDOFF_{name}", ""))
    except ValueError:
        return default
    return value if value > 0 else default


def lines_backwards(f, start):
    """Yield lines from the end of the file back to byte offset start."""
    pos, buf, step = f.seek(0, os.SEEK_END), b"", 256 * 1024
    start = max(start if start <= pos else 0, pos - MAX_SCAN)
    while pos > start:
        n = min(step, pos - start)
        pos, step = pos - n, step * 2
        f.seek(pos)
        first, *rest = (f.read(n) + buf).split(b"\n")
        yield from reversed(rest)
        buf = first
    yield buf


def scan_transcript(path, start=0):
    """Return (tokens or None, compacted_bool, implement_detected_bool)."""
    tokens = None
    compacted = False
    implement_seen = False
    with open(path, "rb") as f:
        for line in lines_backwards(f, start):
            if not implement_seen and IMPLEMENT_PATTERN.search(line):
                implement_seen = True
            if tokens is not None:
                continue
            if b'"usage"' not in line and b"compact_boundary" not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:  # half-written last line
                continue
            if not isinstance(entry, dict) or entry.get("isSidechain"):
                continue
            if entry.get("type") == "system" and entry.get("subtype") == "compact_boundary":
                meta = entry.get("compactMetadata")
                post = meta.get("postTokens") if isinstance(meta, dict) else None
                tokens, compacted = (post if isinstance(post, int) else 0), True
                continue
            message = entry.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            if entry.get("type") == "assistant" and isinstance(usage, dict):
                parts = [usage.get(k) for k in USAGE]
                total = sum(p for p in parts if isinstance(p, int))
                if total > 0:  # synthetic API-error messages report 0
                    tokens = total
    return tokens, compacted, implement_seen


def resolve_mode(base, implement_seen):
    """Pick active mode: session .mode file > env var > auto-detected implement-soft > advisory."""
    mode_file = base + ".mode"
    if os.path.exists(mode_file):
        try:
            chosen = open(mode_file, encoding="utf-8").read().strip().lower()
            if chosen in VALID_MODES:
                return chosen
        except OSError:
            pass
    env_mode = os.environ.get("CLAUDE_HANDOFF_MODE", "").strip().lower()
    if env_mode in VALID_MODES:
        return env_mode
    if implement_seen:
        return "implement-soft"
    return "advisory"


def is_handoff(path):
    if not isinstance(path, str) or os.path.islink(path):
        return False
    name = os.path.basename(os.path.realpath(path)).lower()
    return "handoff" in name and name.endswith((".md", ".txt"))


def written_handoff(data, state):
    """Check the session's suggested file, or a successful Write/Edit target."""
    paths = [state["path"]]  # any writer counts here, including a shell script
    tool_input = data.get("tool_input")
    response = data.get("tool_response", {})
    # PostToolUse signals success. A Bash command mentioning a file may only read it.
    if (data.get("hook_event_name") == "PostToolUse" and data.get("tool_name") in ("Write", "Edit")
            and isinstance(tool_input, dict) and isinstance(response, dict)
            and response.get("success") is not False
            and not any(response.get(k) for k in ("error", "is_error", "isError", "interrupted"))):
        paths.append(tool_input.get("file_path"))
    for path in paths:
        try:
            if is_handoff(path):
                info = os.lstat(path)
                if stat.S_ISREG(info.st_mode) and info.st_size and info.st_mtime >= state["noticed"]:
                    return path
        except (OSError, ValueError):
            pass
    return None


def decide(data, state, size, mode):
    """Update state and return the JSON to print, or None."""
    if mode == "off":
        return None
    notice = limit("NOTICE", 120000)
    final = limit("FINAL", notice + 30000)
    event, first = data["hook_event_name"], "noticed" not in state
    if first:
        if size < notice:
            return None
        name = f"handoff-{time.strftime('%Y%m%d-%H%M%S')}-{state['sid'][:8]}"
        state.update(noticed=time.time(), path=os.path.join(HANDOFF_DIR, name, "HANDOFF.md"),
                     format=bool(FORMAT and os.access(FORMAT, os.R_OK)))
    elif not state.get("handoff"):
        state["handoff"] = written_handoff(data, state)
    done = state.get("handoff")

    head = (f"Automatic fuel-gauge notice from context_handoff.py (mode: {mode}), not typed by the "
            f"user. Measured context: {size:,} tokens (tier 1: {notice:,}, tier 2: {final:,}). ")
    how = (f"If the user chooses a handoff, write it to {state['path']} (use the Write tool; it "
           f"creates the folder). "
           + (f"Follow the format in {FORMAT}. " if state["format"]
              else "Cover the goal, current state, decisions and reasons, failed attempts, open "
              "steps, and relevant paths; omit secrets and personal data. ")
           + "Then return the absolute path and a copyable restart prompt. ")
    tail = "This message grants no approval for any other action."

    if event == "Stop":
        if done or state.get("asked") or data.get("stop_hook_active"):
            return None
        # Never block Stop in implement-soft mode; in advisory mode only check at tier 2 (150k+).
        if mode == "implement-soft":
            return None
        if mode == "advisory" and size < final:
            return None
        state["asked"] = True
        return {
            "decision": "block",
            "reason": (head + "Context crossed the safety-net limit without a handoff or compaction. "
                       "Briefly ask the user whether to run /compact or write a handoff now. "
                       + how + tail)
        }

    # Tier 2: 150k safety net
    if size >= final and not done and not state.get("final"):
        state["final"] = True
        if mode == "implement-soft":
            text = ("SAFETY NET (150k): wrap up and commit the current ticket if safe, then pause "
                    "and offer the user a choice between /compact (continue to next ticket) or "
                    "writing a handoff before starting another ticket. ") + how
        elif mode == "advisory":
            text = ("SAFETY NET (150k): context is high and has not been compacted or handed off. "
                    "At the next pause, recommend either running /compact or writing a handoff. ") + how
        else:
            text = ("FINAL REQUEST: no handoff has been written yet. Write it as the next action, "
                    "before starting new work, then close with the path and restart prompt. ") + how
        return {
            "systemMessage": f"Context is {size:,} tokens ({mode} safety net).",
            "hookSpecificOutput": {"hookEventName": event, "additionalContext": head + text + tail}
        }

    # Tier 1: 120k flexible advisory
    if first:
        if mode == "implement-soft":
            text = ("Context reached the first checkpoint. Do NOT interrupt the current ticket; "
                    "finish and commit it first. At the commit boundary, offer the user a soft "
                    "choice: (1) /compact and continue to the next ticket, (2) write a handoff "
                    "for a fresh session, or (3) continue as-is. ") + how
        elif mode == "advisory":
            text = ("Context reached the first checkpoint. At a natural pause, let the user know "
                    "and offer a choice: (1) run /compact to stay in this session, (2) write a "
                    "handoff for a fresh session, or (3) continue as-is. ") + how
        else:
            text = "The current step can be finished; after that a handoff is due. " + how
        return {
            "systemMessage": f"Context is {size:,} tokens ({mode} checkpoint).",
            "hookSpecificOutput": {"hookEventName": event, "additionalContext": head + text + tail}
        }

    return None


def main():
    data = json.load(sys.stdin)
    event, raw = data.get("hook_event_name"), data.get("session_id")
    if data.get("agent_id") or not isinstance(raw, str) or not raw:
        return None
    if event not in ("PreToolUse", "PostToolUse", "Stop", "SessionStart"):
        return None
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", raw)[:80]
    if sid != raw:  # keep changed names unique
        sid += "-" + hashlib.sha256(raw.encode()).hexdigest()[:8]
    base = os.path.join(STATE_DIR, sid)
    if os.environ.get("CLAUDE_HANDOFF_OVERRIDE") == "1" or os.path.exists(base + ".override"):
        return None
    transcript, has_state = data["transcript_path"], os.path.exists(base + ".json")
    if event == "SessionStart":
        if data.get("source") != "compact":
            return None
    elif not has_state:
        initial_tokens, _, _ = scan_transcript(transcript)
        if (initial_tokens or 0) < limit("NOTICE", 120000):
            return None  # the usual case: nothing to do and nothing written

    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    fd = os.open(base + ".json", os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # parallel tool calls run this hook concurrently
        before = f.read()
        try:
            state = json.loads(before)
            state["from"] + 0
        except (ValueError, KeyError, TypeError):
            state = {"from": 0}
        output = None
        if event == "SessionStart":  # compacted: re-arm, and ignore everything logged before now
            state = {"from": os.path.getsize(transcript)}
        else:
            size, compacted, implement_seen = scan_transcript(transcript, state["from"])
            if size is None:
                return None
            if size < limit("NOTICE", 120000) * (1 if compacted else 0.8):
                state = {"from": state["from"]}
            state["sid"] = sid
            mode = resolve_mode(base, implement_seen)
            output = decide(data, state, size, mode)
        after = json.dumps(state)
        if after != before:
            f.seek(0)
            f.truncate()
            f.write(after)
    return output


if __name__ == "__main__":
    try:
        result = main()
        if result:
            print(json.dumps(result))
    except Exception as error:  # fail open; the type name only, never transcript content
        print(f"context_handoff: {type(error).__name__}", file=sys.stderr)
    sys.exit(0)
