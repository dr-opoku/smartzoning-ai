"""Run with: python3 -B codex/tests/test_context_handoff.py"""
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


class CodexHandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        spec = importlib.util.spec_from_file_location(
            "codex_context_soft_handoff", Path(__file__).resolve().parents[1] / "hooks" / "context_soft_handoff.py")
        self.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hook)
        self.hook.STATE_DIR = str(self.root / "state")
        self.hook.HANDOFF_DIR = str(self.root / "handoffs")
        clean = patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                       if not k.startswith("CODEX_HANDOFF")}, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        self.fire("PreToolUse")

    def fire(self, event, sid="codex-1", tokens=120000, raw_line=None, **extra):
        transcript = self.root / (sid + ".jsonl")
        with transcript.open("a") as log:
            if raw_line:
                print(raw_line, file=log)
            entry = {
                "type": "token_count",
                "payload": {
                    "info": {
                        "total_token_usage": {"input_tokens": tokens * 4},
                        "last_token_usage": {"input_tokens": tokens},
                    }
                },
            }
            print(json.dumps(entry), file=log)
        data = dict(hook_event_name=event, session_id=sid, transcript_path=str(transcript), **extra)
        with patch("sys.stdin", io.StringIO(json.dumps(data))):
            return self.hook.main()

    def state(self, sid="codex-1"):
        return json.loads((self.root / "state" / (sid + ".json")).read_text())

    def write(self, path, sid="codex-1", age=1, content="handoff"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        stamp = self.state(sid)["noticed"] + age
        os.utime(path, (stamp, stamp))

    def text(self, result):
        return result["hookSpecificOutput"]["additionalContext"]

    def test_advisory_default_is_two_tier_and_non_blocking_at_120k(self):
        self.assertIsNone(self.fire("Stop", tokens=120000))
        self.assertIsNone(self.fire("PreToolUse", tokens=140000))
        safety = self.fire("PreToolUse", tokens=150000)
        self.assertIn("SAFETY NET (150k)", self.text(safety))
        self.assertIsNone(self.fire("PreToolUse", tokens=170000))
        self.assertEqual(self.fire("Stop", tokens=150000)["decision"], "block")
        self.assertIsNone(self.fire("Stop", tokens=150000))

    def test_uses_last_token_usage_not_cumulative_total(self):
        # Cumulative total is 4 * 50,000 = 200,000, but last_token_usage is only 50,000 -> silent!
        self.assertIsNone(self.fire("PreToolUse", sid="small", tokens=50000))
        self.assertFalse((self.root / "state" / "small.json").exists())

    def test_implement_soft_auto_detected_and_never_blocks_stop(self):
        res = self.fire(
            "PreToolUse",
            sid="impl",
            tokens=120000,
            raw_line=json.dumps({"role": "user", "content": "/implement ticket-7"}),
        )
        self.assertIn("mode: implement-soft", self.text(res))
        self.assertIn("Do NOT interrupt the current ticket", self.text(res))
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=120000))
        safety = self.fire("PreToolUse", sid="impl", tokens=150000)
        self.assertIn("SAFETY NET (150k)", self.text(safety))
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=155000))

    def test_handoff_mode_and_valid_file_silencing(self):
        with patch.dict(os.environ, {"CODEX_HANDOFF_MODE": "handoff"}):
            first = self.fire("PreToolUse", sid="strict", tokens=120000)
            self.assertIn("current step can be finished", self.text(first))
            path = Path(self.state("strict")["path"])
            self.write(path, sid="strict", content="valid handoff")
            self.assertIsNone(self.fire("PreToolUse", sid="strict", tokens=155000))
            self.assertIsNone(self.fire("Stop", sid="strict", tokens=155000))

    def test_rejects_empty_stale_and_symlink_handoffs(self):
        path = Path(self.state()["path"])
        self.write(path, content="")
        self.fire("PostToolUse", tokens=125000)
        self.assertFalse(self.state().get("handoff"))

        self.write(path, age=-2, content="old")
        self.fire("PostToolUse", tokens=125000)
        self.assertFalse(self.state().get("handoff"))

        path.unlink()
        target = self.root / "real.md"
        self.write(target, content="real")
        os.symlink(target, path)
        self.fire("PostToolUse", tokens=125000)
        self.assertFalse(self.state().get("handoff"))

    def test_post_compact_rearms(self):
        self.assertIsNone(self.fire("PostCompact", tokens=30000))
        self.assertIsNone(self.fire("PreToolUse", tokens=30000))
        self.assertIsNotNone(self.fire("PreToolUse", tokens=120000))

    def test_child_sessions_and_off_mode_ignored(self):
        self.assertIsNone(self.fire("PreToolUse", sid="child", is_child_session=True))
        with patch.dict(os.environ, {"CODEX_HANDOFF_MODE": "off"}):
            self.assertIsNone(self.fire("PreToolUse", sid="off", tokens=160000))

    def run_script(self, payload):
        script = Path(__file__).resolve().parents[1] / "hooks" / "context_soft_handoff.py"
        env = dict(os.environ, HOME=str(self.root), CODEX_HANDOFF_STATE_DIR=str(self.root / "cli"))
        return subprocess.Popen([sys.executable, "-B", str(script)], stdin=subprocess.PIPE, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True), payload

    def test_bad_input_fails_open(self):
        for payload in ("", "[]", "not json", json.dumps({"hook_event_name": "PreToolUse"})):
            proc, data = self.run_script(payload)
            out, err = proc.communicate(data)
            self.assertEqual((proc.returncode, out), (0, ""), payload)
            self.assertLess(len(err), 120)

    def test_parallel_calls_give_one_notice(self):
        payload = json.dumps({
            "hook_event_name": "PreToolUse",
            "session_id": "many",
            "transcript_path": str(self.root / "codex-1.jsonl"),
        })
        running = [self.run_script(payload) for _ in range(10)]
        outputs = [proc.communicate(data)[0] for proc, data in running]
        self.assertEqual(sum(bool(out) for out in outputs), 1)


if __name__ == "__main__":
    unittest.main()
