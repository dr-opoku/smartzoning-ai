#!/usr/bin/env python3
"""Offline zero-dependency unit tests for ollama_context_guard.py."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from ollama_context_guard import (  # noqa: E402
    MODEL_CLASS_PROFILES,
    SYSTEMONE_MAX_BYTES,
    build_receipt,
    check_drift,
    evaluate_budget,
    validate_decision_payload,
)


class TestOllamaContextGuard(unittest.TestCase):
    def test_profiles_present(self) -> None:
        self.assertEqual(set(MODEL_CLASS_PROFILES), {"small", "mid", "large", "decision"})

    def test_check_drift_detects_mismatch(self) -> None:
        res = check_drift(intended_ctx=16_384, allocated_ctx=4_096, native_ctx=32_768)
        self.assertTrue(res["drift_detected"])
        self.assertTrue(any("allocated_ctx" in r for r in res["reasons"]))

    def test_check_drift_clean_when_matching(self) -> None:
        res = check_drift(intended_ctx=16_384, allocated_ctx=16_384, native_ctx=32_768)
        self.assertFalse(res["drift_detected"])
        self.assertEqual(res["reasons"], [])

    def test_check_drift_flags_exceeding_native(self) -> None:
        res = check_drift(intended_ctx=65_536, allocated_ctx=65_536, native_ctx=32_768)
        self.assertTrue(res["drift_detected"])
        self.assertTrue(any("native_ctx" in r for r in res["reasons"]))

    def test_build_receipt_flags_truncation_and_thinking_exhaustion(self) -> None:
        rec = build_receipt(
            model_tag="qwen3:14b",
            endpoint="/api/generate",
            prompt_eval_count=4_000,
            eval_count=256,
            allocated_ctx=4_096,
            intended_ctx=16_384,
            done_reason="length",
            response_text="",
        )
        self.assertTrue(rec["truncation_suspected"])
        self.assertTrue(rec["thinking_exhausted"])
        self.assertTrue(rec["drift"]["drift_detected"])

    def test_evaluate_budget_tiers_and_off_mode(self) -> None:
        self.assertEqual(evaluate_budget("small", 1_000)["tier"], "ok")
        self.assertEqual(evaluate_budget("small", 4_096)["tier"], "tier1")
        self.assertEqual(evaluate_budget("small", 6_144, mode="handoff")["tier"], "tier2")
        self.assertEqual(evaluate_budget("small", 99_999, mode="off")["tier"], "ok")

    def test_validate_decision_payload_enforces_64kib_cap(self) -> None:
        ok_res = validate_decision_payload("route this ticket", {"type": "choice"})
        self.assertTrue(ok_res["ok"])

        big_text = "a" * SYSTEMONE_MAX_BYTES
        bad_res = validate_decision_payload(big_text, {"type": "choice"})
        self.assertFalse(bad_res["ok"])
        self.assertIn("64 KiB", bad_res["error"])


if __name__ == "__main__":
    unittest.main()
