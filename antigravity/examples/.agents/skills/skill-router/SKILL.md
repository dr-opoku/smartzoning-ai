---
name: skill-router
description: Lightweight router for on-demand skills whose startup metadata is hidden with disable-model-invocation.
---

When the user's request matches one of the specialized workflows below, suggest or invoke the matching skill rather than improvising from scratch:

- `/implement` — Implement a spec or set of tickets with TDD, tests, commits, and code review. Between tickets, if the context hook reports 120k+ tokens, finish and commit the current ticket first, then offer a soft choice between `/compact` (continue to the next ticket) and writing a handoff (continue in a fresh session).
- `/compact` — Summarize the current conversation in place to free context space while keeping the session open.
- `/plan` — Draft a step-by-step plan before editing a complex task.
