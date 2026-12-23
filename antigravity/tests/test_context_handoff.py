"""Run with: python3 -B antigravity/tests/test_context_handoff.py"""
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


class AntigravityHandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        spec = importlib.util.spec_from_file_location(
            "agy_context_handoff", Path(__file__).resolve().parents[1] / "hooks" / "context_handoff.py")
        self.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hook)
        self.hook.STATE_DIR = str(self.root / "state")
        self.hook.HANDOFF_DIR = str(self.root / "handoffs")
        clean = patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                       if not k.startswith("AGY_HANDOFF")}, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        self.fire("PreInvocation")

    def fire(self, event, sid="conv-1", tokens=120000, raw_line=None, **extra):
        transcript = self.root / (sid + ".jsonl")
        with transcript.open("a") as log:
            if raw_line:
                print(raw_line, file=log)
            entry = {"usageMetadata": {"promptTokenCount": tokens}}
            print(json.dumps(entry), file=log)
        data = {
            "hookEventName": event,
            "conversationId": sid,
            "transcriptPath": str(transcript),
            "artifactDirectoryPath": str(self.root / "artifacts"),
            "invocationNum": 0,
            "continuationActive": False,
        }
        data.update(extra)
        with patch("sys.stdin", io.StringIO(json.dumps(data))):
            return self.hook.main()

    def state(self, sid="conv-1"):
        return json.loads((self.root / "state" / (sid + ".json")).read_text())

    def write(self, path, sid="conv-1", age=1, content="handoff"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        stamp = self.state(sid)["noticed"] + age
        os.utime(path, (stamp, stamp))

    def msg(self, result):
        return result["injectSteps"][0]["systemMessage"]

    def test_advisory_default_is_two_tier_and_non_blocking_at_120k(self):
        self.assertIsNone(self.fire("Stop", tokens=120000))
        self.assertIsNone(self.fire("PreInvocation", tokens=140000))
        safety = self.fire("PreInvocation", tokens=150000, invocationNum=3)
        self.assertIn("SAFETY NET (150k)", self.msg(safety))
        self.assertIn("/compact", self.msg(safety))
        self.assertIsNone(self.fire("PreInvocation", tokens=170000))
        stop = self.fire("Stop", tokens=150000)
        self.assertEqual(stop["decision"], "continue")
        self.assertIsNone(self.fire("Stop", tokens=150000))

    def test_implement_soft_auto_detected_and_never_forces_stop(self):
        res = self.fire(
            "PreInvocation",
            sid="impl",
            tokens=120000,
            raw_line=json.dumps({"role": "user", "text": "/implement ticket-9"}),
        )
        self.assertIn("mode: implement-soft", self.msg(res))
        self.assertIn("Do NOT interrupt the current ticket", self.msg(res))
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=120000))
        safety = self.fire("PreInvocation", sid="impl", tokens=150000)
        self.assertIn("SAFETY NET (150k)", self.msg(safety))
        self.assertIsNone(self.fire("Stop", sid="impl", tokens=155000))

    def test_handoff_mode_checks_stop_and_silences_after_valid_write(self):
        with patch.dict(os.environ, {"AGY_HANDOFF_MODE": "handoff"}):
            first = self.fire("PreInvocation", sid="strict", tokens=120000)
            self.assertIn("current step can be finished", self.msg(first))
            path = Path(self.state("strict")["path"])
            self.write(path, sid="strict", content="valid handoff")
            self.assertIsNone(self.fire("PreInvocation", sid="strict", tokens=155000))
            self.assertIsNone(self.fire("Stop", sid="strict", tokens=155000))

    def test_rejects_empty_stale_and_symlink_handoffs(self):
        path = Path(self.state()["path"])
        # Empty file
        self.write(path, content="")
        self.fire("PreInvocation", tokens=125000)
        self.assertFalse(self.state().get("handoff"))
        # Stale file
        self.write(path, age=-2, content="old")
        self.fire("PreInvocation", tokens=125000)
        self.assertFalse(self.state().get("handoff"))
        # Symlink
        path.unlink()
        target = self.root / "real.md"
        self.write(target, content="real")
        os.symlink(target, path)
        self.fire("PreInvocation", tokens=125000)
        self.assertFalse(self.state().get("handoff"))

    def test_stop_respects_continuation_active(self):
        self.assertIsNone(self.fire("Stop", tokens=155000, continuationActive=True))

    def test_compaction_rearms(self):
        self.fire(
            "PreInvocation",
            tokens=30000,
            raw_line=json.dumps({"type": "compact", "postTokens": 25000}),
        )
        res = self.fire("PreInvocation", tokens=120000)
        self.assertIsNotNone(res)

    def test_subagents_and_off_mode_ignored(self):
        self.assertIsNone(self.fire("PreInvocation", sid="sub", isSubagent=True))
        with patch.dict(os.environ, {"AGY_HANDOFF_MODE": "off"}):
            self.assertIsNone(self.fire("PreInvocation", sid="off", tokens=160000))

    def run_script(self, payload):
        script = Path(__file__).resolve().parents[1] / "hooks" / "context_handoff.py"
        env = dict(os.environ, HOME=str(self.root), AGY_HANDOFF_STATE_DIR=str(self.root / "cli"))
        return subprocess.Popen([sys.executable, "-B", str(script)], stdin=subprocess.PIPE, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True), payload

    def test_bad_input_fails_open(self):
        for payload in ("", "[]", "not json", json.dumps({"hookEventName": "PreInvocation"})):
            proc, data = self.run_script(payload)
            out, err = proc.communicate(data)
            self.assertEqual((proc.returncode, out), (0, ""), payload)
            self.assertLess(len(err), 120)

    def test_parallel_calls_give_one_notice(self):
        payload = json.dumps({
            "hookEventName": "PreInvocation",
            "conversationId": "many",
            "transcriptPath": str(self.root / "conv-1.jsonl"),
        })
        running = [self.run_script(payload) for _ in range(10)]
        outputs = [proc.communicate(data)[0] for proc, data in running]
        self.assertEqual(sum(bool(out) for out in outputs), 1)


if __name__ == "__main__":
    unittest.main()
