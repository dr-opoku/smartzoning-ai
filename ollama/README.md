# Ollama Token Window Optimization

**Make `num_ctx` explicit, eliminate silent startup truncation, and keep local sessions inside the smart zone—without relying on vendor-specific defaults.**

This guide follows the same three-layer pattern as the rest of this repository (**start small**, **stay clean**, **stop in time**), split into:
- **Part A (Procedural, model-agnostic):** How to control, measure, and guard context across Ollama's API, CLI, and OpenAI-compatible endpoints.
- **Part B (Model-specific template):** Transferable smart-zone / dumb-zone budgets across model classes—from small `3B–9B` models to `70B+` models and native decision models like `nemotron-3.5-decision`.

---

## Part A — Procedural & Model-Agnostic Playbook

### A.1 Interface Matrix (Where `num_ctx` Silently Breaks)

| Interface | `num_ctx` Control | `system` Separation | Gotcha |
| :--- | :--- | :--- | :--- |
| **Native HTTP** (`/api/generate`, `/api/chat`) | `options.num_ctx` per request | `system` / `role: "system"` | Full control; recommended for wrappers and scripts |
| **`ollama run` CLI** | `Modelfile` or `OLLAMA_CONTEXT_LENGTH` | `Modelfile` `SYSTEM` | No `--num-ctx` flag; use `/set parameter num_ctx <N>` interactively |
| **OpenAI-compatible** (`/v1/chat/completions`) | **Ignored in payload** | `role: "system"` | Must configure via `OLLAMA_CONTEXT_LENGTH` or `Modelfile` |
| **Decision API** (`/v1/systemone`, v0.35.0+) | **Ignored in payload** | `instructions` / `criteria` | Hard **64 KiB** text+schema cap; never truncates (errors instead) |

### A.2 Deliberate `num_ctx` Configuration

Never inherit Ollama's auto-default—recent versions scale it automatically by detected server VRAM tier (`4096` <24 GiB, `32768` 24–48 GiB, `262144` ≥48 GiB), which causes the same prompt to behave differently across machines.

**Precedence (highest → lowest):**
1. Per-request `options.num_ctx` *(native `/api/*` only)*
2. `Modelfile` `PARAMETER num_ctx <N>`
3. Server env var `OLLAMA_CONTEXT_LENGTH=<N>` *(note: `OLLAMA_NUM_CTX` is ignored)*
4. Ollama auto-default

**Always check both ceilings:**
- `POST /api/show` → native max (`model_info.<arch>.context_length`) and `Modelfile` defaults.
- `GET /api/ps` (or `ollama ps`) → **actually allocated** runtime `context_length`.

### A.3 Prevent Silent Truncation & Thinking Exhaustion

- Default `truncate: true` drops tokens from the **front** of single prompts, which silently erases system instructions concatenated at the start of `prompt`.
- Separate `system` (or `Modelfile` `SYSTEM`) from `prompt` and keep static prefixes byte-identical (no shifting timestamps) so implicit KV-cache reuse hits across calls.
- On thinking models (`qwen3`, `gemma4`, `deepseek-r1`), hidden reasoning tokens consume `num_predict`. Use `think: false` for fast mechanical tasks, and treat `done_reason: "length"` with empty output as thinking-budget exhaustion.

### A.4 Measure Turn-1 Startup Bloat

Send a tiny fixed probe (`"Reply with OK"`) and record:
- `prompt_eval_count` (includes `TEMPLATE`, special tokens, `SYSTEM`, tool schemas, and prompt)
- `allocated_ctx` from `/api/ps`
- `done_reason` and `eval_count`

Use [`Modelfile.lean.example`](Modelfile.lean.example) as a starting point:

```bash
ollama create lean-local -f ollama/Modelfile.lean.example
```

---

## Part B — Model-Specific Smart-Zone / Dumb-Zone Template

Advertised context length is a **storage limit**, not a reasoning limit. Long-context benchmarks (RULER, NoLiMa, Lost in the Middle) show U-shaped attention: strong at the start and end, weak in the middle.

Use these starting budgets (defined as `MODEL_CLASS_PROFILES` in [`ollama_context_guard.py`](ollama_context_guard.py)) and calibrate per model with a short recall check:

| Model Class | Typical Native Max | Baseline `num_ctx` | Turn-1 Startup Cap | Tier 1 (Flexible Zone) | Tier 2 (Safety Net) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`small` (3B–9B)** | 32K–128K | `8,192–16,384` | `≤ 500–1,000` | `~4K–6K` (50%) | `~6K–8K` (75%) |
| **`mid` (14B–32B)** | 32K–128K | `16,384–32,768` | `≤ 1,000–2,000` | `~8K–12K` (50%) | `~12K–16K` (75%) |
| **`large` (70B+ / MoE)** | 128K–256K+ | `32,768–65,536` | `≤ 2,000–4,000` | `~16K–24K` (45%) | `~24K–32K` (70%) |
| **`decision` (e.g. `nemotron-3.5-decision`, 8B)** | 131,072 | Match workload | Minimal `instructions` | Single-pass (`output_tokens: 1`) | Hard **64 KiB** text+schema cap |

### Native Decision Model Snippet (`nemotron-3.5-decision`)

Use a native decision model as a **front-door router** before waking a generative model (single forward pass, zero prose bloat):

```dockerfile
FROM nemotron-3.5-decision
PARAMETER num_ctx 16384
```

On `/v1/systemone`, keep `text + schema <= 65,536` UTF-8 bytes—`validate_decision_payload()` in [`ollama_context_guard.py`](ollama_context_guard.py) enforces this before sending a request.

---

## Driver vs. Fuel Gauge (`ollama_context_guard.py`)

[`ollama_context_guard.py`](ollama_context_guard.py) is a single zero-dependency module providing:
- `check_drift(intended_ctx, allocated_ctx, native_ctx)` — detects auto-default drift and over-allocation.
- `build_receipt(...)` — emits a standardized JSON measurement receipt with `truncation_suspected` and `thinking_exhausted` flags.
- `evaluate_budget(model_class, prompt_tokens, mode="advisory")` — two-tier smart-zone guard (`advisory`, `handoff`, `off`).
- `validate_decision_payload(text, schema)` — enforces `/v1/systemone`'s hard `64 KiB` text+schema limit.

---

## Quick Verification (Offline, Zero Dependencies)

```bash
python3 -B ollama/tests/test_ollama_context_guard.py
```
