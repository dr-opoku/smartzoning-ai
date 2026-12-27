# Contributing to SmartZoningAI

Contributions are welcome — whether you are fixing a bug, improving documentation, sharing measured before/after token baselines, or adding support for another AI coding agent.

## Guiding Principles

1. **Zero external dependencies:** Hooks and guards must run on stock Python 3.9+ with no `pip install` step.
2. **Fail open & stay local:** Hooks must never make network calls, must never block a user's workflow on errors, and must validate handoff files safely (reject empty, stale, or symlinked files).
3. **Measure before and after:** Startup optimization guides should include reproducible commands and real before/after token measurements (noting the CLI version and model).
4. **Cross-tool parity:** New hooks should follow the same four modes (`advisory`, `implement-soft`, `handoff`, `off`) and two-tier thresholds (`120k` / `150k` for large cloud models, or model-class profiles for local runners).

## Running Tests Locally

Before opening a pull request, run the full offline test suite:

```bash
python3 -B antigravity/tests/test_context_handoff.py && \
python3 -B claude/tests/test_context_handoff.py && \
python3 -B codex/tests/test_context_handoff.py && \
python3 -B ollama/tests/test_ollama_context_guard.py && \
python3 -B tests/test_hook_parity.py
```

All tests must pass with zero network access and zero extra packages installed.

## Adding a New Tool Guide

If you want to add another tool (e.g., Aider, OpenCode, Cursor, Cline):

1. Open an issue or discussion first to align on scope.
2. Create a top-level folder (`<tool>/`) with a `README.md`, runnable hook or config template, and offline unit tests under `<tool>/tests/`.
3. Update `tests/test_hook_parity.py` if adding a hook, and link the new guide from the root `README.md`.

## License

By contributing, you agree that your contributions will be licensed under the repository's [MIT License](LICENSE.md).
