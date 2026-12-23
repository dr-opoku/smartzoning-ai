"""Run with: python3 -B claude/tests/test_context_handoff.py"""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        spec = importlib.util.spec_from_file_location(
            "context_handoff", Path(__file__).resolve().parents[1] / "hooks" / "context_handoff.py")
        self.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hook)
        self.hook.STATE_DIR = str(self.root / "state")
        self.hook.HANDOFF_DIR = str(self.root / "handoffs")
        clean = patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                       if not k.startswith("CLAUDE_HANDOFF")}, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        self.fire("PreToolUse")

    def fire(self, event, sid="first", tokens=120000, raw_line=None, **extra):
        transcript = self.root / (sid + ".jsonl")
        with transcript.open("a") as log:
            if raw_line:
                print(raw_line, file=log)
            entry = {"type": "assistant", "message": {"usage": {"input_tokens": tokens}}}
            print(json.dumps(entry), file=log)
        data = dict(hook_event_name=event, session_id=sid, transcript_path=str(transcript),
                    cwd=str(self.root), **extra)
        with patch("sys.stdin", io.StringIO(json.dumps(data))):
            return self.hook.main()

    def state(self, sid="first"):
        return json.loads((self.root / "state" / (sid + ".json")).read_text())

    def write(self, path, sid="first", age=1, content="handoff"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        stamp = self.state(sid)["noticed"] + age
        os.utime(path, (stamp, stamp))

    def text(self, result):
        return result["hookSpecificOutput"]["additionalContext"]

    def test_advisory_default_is_two_tier_and_non_blocking_at_120k(self):
        # At 120k: advisory notice fired in setUp; Stop does NOT block so user can /compact.
        self.assertIsNone(self.fire("Stop", tokens=120000))
        self.assertIsNone(self.fire("PreToolUse", tokens=140000))
        # At 150k: safety net fires once, and Stop checks once.
        safety = self.fire("PreToolUse", tokens=150000)
        self.assertIn("SAFETY NET (150k)", self.text(safety))
        self.assertIn("/compact", self.text(safety))
        self.assertIsNone(self.fire("PreToolUse", tokens=170000))
        self.assertEqual(self.fire("Stop", tokens=150000)["decision"], "block")
        self.assertIsNone(self.fire("Stop", tokens=150000))

    def test_implement_soft_auto_detected_and_never_blocks_stop(self):
        res = self.fire(
            "PreToolUse",
            sid="impl",
            tokens=120000,
            raw_line=json.dumps({"type": "user", "message": "/implement ticket-42"}),
        )
        self.assertIn("mode: implement-soft", self.text(res))
        self.assertIn("Do NOT interrupt the current ticket", self.text(res))
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=120000))
        safety = self.fire("PreToolUse", sid="impl", tokens=150000)
        self.assertIn("SAFETY NET (150k)", self.text(safety))
        self.assertIn("commit", self.text(safety))
        # Even at 150k+, implement-soft never blocks Stop.
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=155000))

    def test_handoff_mode_blocks_stop_and_fires_final_at_150k(self):
        with patch.dict(os.environ, {"CLAUDE_HANDOFF_MODE": "handoff"}):
            first = self.fire("PreToolUse", sid="strict", tokens=120000)
            self.assertIn("current step can be finished", self.text(first))
            self.assertIsNone(self.fire("PreToolUse", sid="strict", tokens=140000))
            final = self.fire("PreToolUse", sid="strict", tokens=150000)
            self.assertIn("FINAL REQUEST", self.text(final))
            self.assertEqual(self.fire("Stop", sid="strict", tokens=150000)["decision"], "block")

    def test_mode_off_and_override_are_silent(self):
        with patch.dict(os.environ, {"CLAUDE_HANDOFF_MODE": "off"}):
            self.assertIsNone(self.fire("PreToolUse", sid="muted", tokens=160000))
        with patch.dict(os.environ, {"CLAUDE_HANDOFF_OVERRIDE": "1"}):
            self.assertIsNone(self.fire("PreToolUse", sid="ovr", tokens=160000))
        (self.root / "state" / "file.override").touch()
        self.assertIsNone(self.fire("PreToolUse", sid="file", tokens=160000))

    def test_shell_commands_cannot_claim_another_sessions_handoff(self):
        self.fire("PreToolUse", sid="second")
        other = Path(self.state("second")["path"])
        self.write(other, sid="second")
        for command in (f"cat {other}", f"ls {other}", f"cd {other.parent} && head HANDOFF.md",
                        f"echo text > {other}"):
            self.fire("PostToolUse", tool_name="Bash", tool_input={"command": command})
            self.assertFalse(self.state().get("handoff"), command)
        self.assertIsNone(self.fire("Stop", sid="second", tokens=150000))

    def test_suggested_path_counts_regardless_of_writer(self):
        path = Path(self.state()["path"])
        self.write(path)
        self.fire("PostToolUse", tool_name="Bash", tool_input={"command": "python3 gen.py"})
        self.assertEqual(self.state()["handoff"], str(path))
        self.assertIsNone(self.fire("Stop", tokens=150000))

    def test_only_successful_write_or_edit_counts_for_other_paths(self):
        for tool in ("Write", "Edit"):
            self.fire("PreToolUse", sid=tool)
            path = self.root / (tool + "-handoff.txt")
            self.write(path, sid=tool)
            args = dict(sid=tool, tool_name=tool, tool_input={"file_path": str(path)})
            self.fire("PreToolUse", **args)
            for failure in ({"success": False}, {"error": "failed"}, {"is_error": True},
                            {"isError": True}, {"interrupted": True}):
                self.fire("PostToolUse", tool_response=failure, **args)
                self.assertFalse(self.state(tool).get("handoff"), failure)
            self.fire("PostToolUse", tool_response={}, **args)
            self.assertEqual(self.state(tool)["handoff"], str(path))
            self.assertIsNone(self.fire("Stop", sid=tool, tokens=150000))

    def test_reject_stale_empty_missing_symlink_and_unrelated_paths(self):
        self.write(self.root / "stale-handoff.md", age=-0.25)
        self.write(self.root / "empty-handoff.md", content="")
        self.write(self.root / "notes.md")
        target = self.root / "real-target.md"
        self.write(target)
        link = self.root / "link-handoff.md"
        os.symlink(target, link)
        (self.root / "folder-handoff.txt").mkdir()
        for name in ("stale-handoff.md", "empty-handoff.md", "missing-handoff.md",
                     "link-handoff.md", "folder-handoff.txt", "notes.md"):
            self.fire("PostToolUse", tool_name="Write", tool_response={},
                      tool_input={"file_path": str(self.root / name)})
            self.assertFalse(self.state().get("handoff"), name)

    def test_silent_below_the_threshold(self):
        self.assertIsNone(self.fire("PreToolUse", sid="small", tokens=119999))
        self.assertIsNone(self.fire("Stop", sid="small", tokens=119999))
        self.assertFalse((self.root / "state" / "small.json").exists())

    def test_raising_notice_shifts_final_threshold(self):
        with patch.dict(os.environ, {"CLAUDE_HANDOFF_NOTICE": "200000"}):
            first = self.text(self.fire("PreToolUse", sid="big", tokens=200000))
            self.assertIn("200,000", first)
            self.assertIsNone(self.fire("PreToolUse", sid="big", tokens=229999))
            self.assertIn("SAFETY NET", self.text(self.fire("PreToolUse", sid="big", tokens=230000)))

    def test_compaction_rearms(self):
        self.assertIsNone(self.fire("SessionStart", source="compact"))
        self.assertIsNone(self.fire("PreToolUse", tokens=30000))
        self.assertIsNotNone(self.fire("PreToolUse", tokens=120000))

    def test_subagents_are_ignored(self):
        self.assertIsNone(self.fire("PreToolUse", sid="sub", agent_id="a1"))

    def run_script(self, payload):
        script = Path(__file__).resolve().parents[1] / "hooks" / "context_handoff.py"
        env = dict(os.environ, HOME=str(self.root), CLAUDE_HANDOFF_STATE_DIR=str(self.root / "cli"))
        return subprocess.Popen([sys.executable, "-B", str(script)], stdin=subprocess.PIPE, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True), payload

    def test_bad_input_never_breaks_the_session(self):
        log = self.root / "broken.jsonl"
        log.write_text('{"type":"assistant","message":{"usage":{"input_tokens":130000}}}\n{"usage"')
        good = {"hook_event_name": "PreToolUse", "session_id": "x"}
        for payload in ("", "[]", "not json", json.dumps(good),
                        json.dumps({**good, "transcript_path": "/nonexistent"})):
            process, data = self.run_script(payload)
            out, err = process.communicate(data)
            self.assertEqual((process.returncode, out), (0, ""), payload)
            self.assertLess(len(err), 100)
        process, data = self.run_script(json.dumps({**good, "transcript_path": str(log)}))
        self.assertIn("130,000", process.communicate(data)[0])

    def test_parallel_calls_give_one_notice(self):
        payload = json.dumps({"hook_event_name": "PreToolUse", "session_id": "many",
                              "transcript_path": str(self.root / "first.jsonl")})
        running = [self.run_script(payload) for _ in range(12)]
        outputs = [process.communicate(data)[0] for process, data in running]
        self.assertEqual(sum(bool(out) for out in outputs), 1)


if __name__ == "__main__":
    unittest.main()
