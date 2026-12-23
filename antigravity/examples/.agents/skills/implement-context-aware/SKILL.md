---
name: implement-context-aware
description: "Implement a spec or set of tickets with clean commit-boundary checkpoints for /compact vs. handoff."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

If the user passes a ticket reference, fetch it (and its spec, if any) from the issue tracker and state its title before starting. If the reference is ambiguous, ask.

Call the Skill tool with "tdd" where possible, at pre-agreed seams.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, commit your work to the current branch.

Then call the Skill tool with "code-review" to review all commits made in this session. Commit any fixes on top.

## Context-Window Checkpoint (Between Tickets)

Never stop mid-ticket because of a context-size notice; finish, verify, and commit the current ticket first.

After committing and reviewing a ticket—and before starting the next ticket—if the context hook has flagged 120k+ tokens (or the session feels heavy), pause and offer the user a soft choice:
1. Run `/compact` and continue to the next ticket in this session.
2. Write a handoff note and continue in a fresh session.
3. Continue to the next ticket as-is.
