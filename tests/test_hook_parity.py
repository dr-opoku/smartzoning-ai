#!/usr/bin/env python3
"""Offline parity checks across the three standalone hooks and Ollama guard."""

from __future__ import annotations

import importlib.util
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOKS = (
    ROOT / "antigravity/hooks/context_handoff.py",
    ROOT / "claude/hooks/context_handoff.py",
    ROOT / "codex/hooks/context_soft_handoff.py",
)
OLLAMA_GUARD = ROOT / "ollama/ollama_context_guard.py"
EXPECTED_MODES = ("advisory", "implement-soft", "handoff", "off")
SPDX_HEADER_RE = re.compile(r"(?m)^# Copyright \(c\) [^\n]+\n# SPDX-License-Identifier: MIT$")


def load_module(path: pathlib.Path):
    name = f"_parity_{path.parent.parent.name}_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestHookParity(unittest.TestCase):
    def test_hook_modes_and_thresholds(self) -> None:
        for path in HOOKS:
            with self.subTest(hook=str(path.relative_to(ROOT))):
                mod = load_module(path)
                self.assertEqual(mod.VALID_MODES, EXPECTED_MODES)
                text = path.read_text(encoding="utf-8")
                self.assertIn('limit("NOTICE", 120000)', text)
                self.assertIn('limit("FINAL", notice + 30000)', text)

    def test_spdx_mit_headers(self) -> None:
        for path in (*HOOKS, OLLAMA_GUARD):
            with self.subTest(file=str(path.relative_to(ROOT))):
                head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:5])
                self.assertRegex(head, SPDX_HEADER_RE)

    def test_ollama_guard_exports(self) -> None:
        mod = load_module(OLLAMA_GUARD)
        self.assertIsInstance(mod.MODEL_CLASS_PROFILES, dict)
        for name in ("check_drift", "build_receipt", "evaluate_budget", "validate_decision_payload"):
            self.assertTrue(callable(getattr(mod, name)), name)


if __name__ == "__main__":
    unittest.main()
