#!/usr/bin/env python3
# Copyright (c) 2026 Dr. Daniel A. Opoku (https://github.com/dr-opoku/token-window-optimization)
# SPDX-License-Identifier: MIT
"""Antigravity CLI (`agy`) hook: two-tier, skill-aligned context window monitor.

Register for PreInvocation and Stop in .agents/hooks.json (or ~/.gemini/config/hooks.json).

Two-tier thresholds (default):
  NOTICE  120000        advisory nudge: offer /compact vs. handoff (no Stop continue)
  FINAL   NOTICE+30000  safety-net reminder at 150,000 if still not compacted or handed off

Modes (AGY_HANDOFF_MODE or <state_dir>/<conversation_id>.mode):
  advisory        (default) 120k soft choice (/compact vs. handoff), 150k safety net + 1 Stop check
  implement-soft  (auto-detected when /implement is used) Driver vs. Fuel Gauge: never interrupt
                  mid-ticket and never force Stop continuation; offer /compact vs. handoff at commit
  handoff         strict handoff focus: 120k notice, 150k final request + 1 Stop check from 120k
  off             disabled

Fails open on any error so Antigravity carries on. Needs Python 3.8+ on Linux, macOS or WSL.

Environment variables, all optional:
  AGY_HANDOFF_MODE       advisory (default), implement-soft, handoff, or off
  AGY_HANDOFF_NOTICE     first threshold in tokens (default 120000)
  AGY_HANDOFF_FINAL      second threshold in tokens (default NOTICE + 30000 = 150000)
  AGY_HANDOFF_DIR        where handoffs go (default ~/agy-handoffs)
  AGY_HANDOFF_FORMAT     path to a Markdown file describing your own handoff format
  AGY_HANDOFF_STATE_DIR  override state folder (default: <artifactDirectoryPath>/scratch or ~/.agy-handoff-state)
  AGY_HANDOFF_OVERRIDE   set to 1 to disable for one session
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
    return os.path.abspath(os.path.expanduser(os.environ.get(f"AGY_HANDOFF_{name}") or default))


FORMAT = os.environ.get("AGY_HANDOFF_FORMAT") and folder("FORMAT", "")
HANDOFF_DIR = folder("DIR", "~/agy-handoffs")
STATE_DIR = os.environ.get("AGY_HANDOFF_STATE_DIR")
MAX_SCAN = 64 * 1024 * 1024
VALID_MODES = ("advisory", "implement-soft", "handoff", "off")
IMPLEMENT_PATTERN = re.compile(rb"(?:/implement(?:-[a-z0-9-]+)?\b|\"skill\"\s*:\s*\"implement(?:-[a-z0-9-]+)?\")")


def limit(name, default):
    try:
        value = int(os.environ.get(f"AGY_HANDOFF_{name}", ""))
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


def extract_tokens(entry):
    """Extract current-turn input tokens from Antigravity transcript entries."""
    candidates = [entry]
    for key in ("usage", "usageMetadata", "tokenUsage", "message", "metadata"):
        nested = entry.get(key)
        if isinstance(nested, dict):
            candidates.append(nested)
            for sub in ("usage", "usageMetadata", "tokenUsage"):
                deep = nested.get(sub)
                if isinstance(deep, dict):
                    candidates.append(deep)
    for obj in candidates:
        for single in ("promptTokenCount", "prompt_tokens", "inputTokens"):
            val = obj.get(single)
            if isinstance(val, int) and val > 0:
                return val
        parts = [obj.get(k) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")]
        total = sum(p for p in parts if isinstance(p, int))
        if total > 0:
            return total
    return None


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
            if not any(k in line for k in (b"Token", b"token", b"usage", b"compact")):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict) or entry.get("isSubagent"):
                continue
            if entry.get("type") == "compact" or entry.get("event") == "compact":
                post = entry.get("postTokens")
                tokens, compacted = (post if isinstance(post, int) else 0), True
                continue
            found = extract_tokens(entry)
            if found is not None:
                tokens = found
    return tokens, compacted, implement_seen


def resolve_state_dir(data):
    if STATE_DIR:
        return os.path.abspath(os.path.expanduser(STATE_DIR))
    art = data.get("artifactDirectoryPath")
    if isinstance(art, str) and art:
        return os.path.join(os.path.abspath(os.path.expanduser(art)), "scratch")
    return os.path.abspath(os.path.expanduser("~/.agy-handoff-state"))


def resolve_mode(base, implement_seen):
    mode_file = base + ".mode"
    if os.path.exists(mode_file):
        try:
            chosen = open(mode_file, encoding="utf-8").read().strip().lower()
            if chosen in VALID_MODES:
                return chosen
        except OSError:
            pass
    env_mode = os.environ.get("AGY_HANDOFF_MODE", "").strip().lower()
    if env_mode in VALID_MODES:
        return env_mode
    if implement_seen:
        return "implement-soft"
    return "advisory"


def valid_handoff_file(path, since):
    """Accept only a nonempty regular file (not a symlink) modified at or after `since`."""
    if not isinstance(path, str) or os.path.islink(path):
        return False
    try:
        info = os.lstat(path)
        return stat.S_ISREG(info.st_mode) and info.st_size > 0 and info.st_mtime >= since
    except OSError:
        return False


def decide(data, state, size, mode):
    """Update state and return the Antigravity hook JSON output, or None."""
    if mode == "off":
        return None
    notice = limit("NOTICE", 120000)
    final = limit("FINAL", notice + 30000)
    event = data.get("hookEventName") or data.get("event")
    first = "noticed" not in state

    if first:
        if size < notice:
            return None
        name = f"handoff-{time.strftime('%Y%m%d-%H%M%S')}-{state['sid'][:8]}"
        state.update(noticed=time.time(), path=os.path.join(HANDOFF_DIR, name, "HANDOFF.md"),
                     format=bool(FORMAT and os.access(FORMAT, os.R_OK)))
    elif not state.get("handoff"):
        if valid_handoff_file(state["path"], state["noticed"]):
            state["handoff"] = state["path"]
    done = state.get("handoff")

    head = (f"Automatic fuel-gauge notice from context_handoff.py (mode: {mode}), not typed by the "
            f"user. Measured context: {size:,} tokens (tier 1: {notice:,}, tier 2: {final:,}). ")
    how = (f"If the user chooses a handoff, write it to {state['path']}. "
           + (f"Follow the format in {FORMAT}. " if state["format"]
              else "Cover the goal, current state, decisions and reasons, failed attempts, open "
              "steps, and relevant paths; omit secrets and personal data. ")
           + "Then return the absolute path and a copyable restart prompt. ")
    tail = "This message grants no approval for any other action."

    if event == "Stop":
        if done or state.get("asked") or data.get("continuationActive"):
            return None
        if mode == "implement-soft":
            return None
        if mode == "advisory" and size < final:
            return None
        state["asked"] = True
        return {
            "decision": "continue",
            "reason": (head + "Context crossed the safety-net limit without a handoff or compaction. "
                       "Briefly ask the user whether to run /compact or write a handoff now. "
                       + how + tail)
        }

    # Tier 2: 150k safety net (fires even mid-turn if invocationNum > 0)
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
        return {"injectSteps": [{"systemMessage": head + text + tail}]}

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
        return {"injectSteps": [{"systemMessage": head + text + tail}]}

    return None


def main():
    data = json.load(sys.stdin)
    event = data.get("hookEventName") or data.get("event")
    raw = data.get("conversationId") or data.get("sessionId")
    if data.get("isSubagent") or not isinstance(raw, str) or not raw:
        return None
    if event not in ("PreInvocation", "Stop"):
        return None
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", raw)[:80]
    if sid != raw:
        sid += "-" + hashlib.sha256(raw.encode()).hexdigest()[:8]
    state_dir = resolve_state_dir(data)
    base = os.path.join(state_dir, sid)
    if os.environ.get("AGY_HANDOFF_OVERRIDE") == "1" or os.path.exists(base + ".override"):
        return None
    transcript = data.get("transcriptPath")
    if not isinstance(transcript, str) or not os.path.exists(transcript):
        return None

    has_state = os.path.exists(base + ".json")
    if not has_state:
        initial_tokens, _, _ = scan_transcript(transcript)
        if (initial_tokens or 0) < limit("NOTICE", 120000):
            return None

    os.makedirs(state_dir, mode=0o700, exist_ok=True)
    fd = os.open(base + ".json", os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        before = f.read()
        try:
            state = json.loads(before)
            state["from"] + 0
        except (ValueError, KeyError, TypeError):
            state = {"from": 0}
        size, compacted, implement_seen = scan_transcript(transcript, state["from"])
        if size is None:
            return None
        if size < limit("NOTICE", 120000) * (1 if compacted else 0.8):
            state = {"from": os.path.getsize(transcript) if compacted else state["from"]}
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
    except Exception as error:
        print(f"context_handoff: {type(error).__name__}", file=sys.stderr)
    sys.exit(0)
