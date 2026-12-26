#!/usr/bin/env python3
# Copyright (c) 2026 Dr. Daniel A. Opoku (https://github.com/dr-opoku/token-window-optimization)
# SPDX-License-Identifier: MIT
"""Zero-dependency context-window guard for Ollama workflows.

Provides:
- MODEL_CLASS_PROFILES: transferable smart-zone / dumb-zone budgets by class.
- check_drift(): compare intended, /api/ps allocated, and /api/show native ctx.
- build_receipt(): standardized JSON receipt with truncation & thinking checks.
- evaluate_budget(): two-tier advisory / handoff / off guard.
- validate_decision_payload(): enforce /v1/systemone 64 KiB text+schema cap.
"""

from __future__ import annotations

import json
from typing import Any

SYSTEMONE_MAX_BYTES = 65_536  # Hard 64 KiB text + schema limit on /v1/systemone

MODEL_CLASS_PROFILES: dict[str, dict[str, Any]] = {
    "small": {
        "label": "Small generative (3B-9B)",
        "baseline_num_ctx": 8_192,
        "startup_cap": 1_000,
        "tier1_tokens": 4_096,
        "tier2_tokens": 6_144,
    },
    "mid": {
        "label": "Mid-sized generative (14B-32B)",
        "baseline_num_ctx": 16_384,
        "startup_cap": 2_000,
        "tier1_tokens": 8_192,
        "tier2_tokens": 12_288,
    },
    "large": {
        "label": "Large / MoE generative (70B+)",
        "baseline_num_ctx": 32_768,
        "startup_cap": 4_000,
        "tier1_tokens": 16_384,
        "tier2_tokens": 24_576,
    },
    "decision": {
        "label": "Native decision model (e.g., nemotron-3.5-decision)",
        "baseline_num_ctx": 16_384,
        "startup_cap": 512,
        "tier1_tokens": 12_000,
        "tier2_tokens": 15_000,
        "max_payload_bytes": SYSTEMONE_MAX_BYTES,
    },
}


def check_drift(
    intended_ctx: int | None,
    allocated_ctx: int | None,
    native_ctx: int | None = None,
) -> dict[str, Any]:
    """Detect silent num_ctx mismatch between intended, /api/ps, and /api/show."""
    reasons: list[str] = []
    if intended_ctx is None:
        reasons.append("intended_num_ctx_unset")
    if allocated_ctx is None:
        reasons.append("allocated_ctx_unknown")
    if intended_ctx is not None and allocated_ctx is not None and intended_ctx != allocated_ctx:
        reasons.append(f"allocated_ctx ({allocated_ctx}) != intended_ctx ({intended_ctx})")
    if native_ctx is not None and intended_ctx is not None and intended_ctx > native_ctx:
        reasons.append(f"intended_ctx ({intended_ctx}) > native_ctx ({native_ctx})")

    return {
        "intended_ctx": intended_ctx,
        "allocated_ctx": allocated_ctx,
        "native_ctx": native_ctx,
        "drift_detected": len(reasons) > 0,
        "reasons": reasons,
    }


def build_receipt(
    *,
    model_tag: str,
    endpoint: str,
    prompt_eval_count: int,
    eval_count: int,
    allocated_ctx: int,
    intended_ctx: int | None = None,
    native_ctx: int | None = None,
    done_reason: str = "stop",
    response_text: str = "",
    output_reserve: int = 256,
) -> dict[str, Any]:
    """Build a standardized measurement receipt with silent-failure flags."""
    drift = check_drift(intended_ctx, allocated_ctx, native_ctx)
    truncation_suspected = prompt_eval_count >= max(0, allocated_ctx - output_reserve)
    thinking_exhausted = done_reason == "length" and not response_text.strip()

    return {
        "model_tag": model_tag,
        "endpoint": endpoint,
        "prompt_eval_count": prompt_eval_count,
        "eval_count": eval_count,
        "allocated_ctx": allocated_ctx,
        "done_reason": done_reason,
        "truncation_suspected": truncation_suspected,
        "thinking_exhausted": thinking_exhausted,
        "drift": drift,
    }


def evaluate_budget(
    model_class: str,
    prompt_tokens: int,
    mode: str = "advisory",
) -> dict[str, Any]:
    """Return a two-tier smart-zone / dumb-zone advisory for the given model class."""
    if mode == "off":
        return {"mode": "off", "tier": "ok", "message": ""}
    if mode not in {"advisory", "handoff"}:
        raise ValueError(f"Unsupported mode: {mode!r}")
    if model_class not in MODEL_CLASS_PROFILES:
        raise ValueError(f"Unsupported model_class: {model_class!r}")

    profile = MODEL_CLASS_PROFILES[model_class]
    t1 = profile["tier1_tokens"]
    t2 = profile["tier2_tokens"]

    if prompt_tokens >= t2:
        msg = (
            f"Tier 2 ({prompt_tokens} >= {t2} tok): write a handoff before continuing."
            if mode == "handoff"
            else f"Tier 2 ({prompt_tokens} >= {t2} tok): safety net reached — compact or hand off."
        )
        return {"mode": mode, "tier": "tier2", "message": msg}
    if prompt_tokens >= t1:
        msg = (
            f"Tier 1 ({prompt_tokens} >= {t1} tok): finish current step, then write a handoff."
            if mode == "handoff"
            else f"Tier 1 ({prompt_tokens} >= {t1} tok): consider compacting, handing off, or continuing."
        )
        return {"mode": mode, "tier": "tier1", "message": msg}
    return {"mode": mode, "tier": "ok", "message": ""}


def validate_decision_payload(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Enforce the hard 64 KiB text + schema payload cap on /v1/systemone."""
    text_bytes = len(text.encode("utf-8"))
    schema_bytes = len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    total_bytes = text_bytes + schema_bytes
    if total_bytes > SYSTEMONE_MAX_BYTES:
        return {
            "ok": False,
            "total_bytes": total_bytes,
            "limit_bytes": SYSTEMONE_MAX_BYTES,
            "error": (
                f"/v1/systemone text+schema payload is {total_bytes} bytes, "
                f"exceeding the {SYSTEMONE_MAX_BYTES}-byte (64 KiB) limit."
            ),
        }
    return {
        "ok": True,
        "total_bytes": total_bytes,
        "limit_bytes": SYSTEMONE_MAX_BYTES,
        "error": "",
    }
