# Security Policy

## Security Model of SmartZoningAI Hooks

SmartZoningAI ships small, auditable Python scripts intended to be run locally by AI coding CLI hooks:

- **Offline & zero dependencies:** Only the Python 3.9+ standard library is used. No network calls are made and no third-party packages are required.
- **Fail-open behavior:** Any unexpected error exits cleanly so your coding session is never blocked.
- **Filesystem safeguards:** Handoff verification rejects empty files, stale files, and symlinks (`O_NOFOLLOW` / `is_symlink()` checks).
- **No secret exfiltration:** Hooks inspect local token counts and session metadata only; nothing is transmitted externally.

## Supported Versions

Security fixes are applied to the `main` branch.

## Reporting a Vulnerability

If you discover a security issue (for example, path traversal, symlink bypass, command injection, or unintended data exposure in a hook or config template):

1. **Please do not open a public GitHub Issue.**
2. Use GitHub's **Private Vulnerability Reporting** feature under the repository's **Security** tab (`Report a vulnerability`), or contact the maintainer privately via their GitHub profile.
3. Include a clear description of the issue, reproduction steps, and affected file(s).

You can expect an acknowledgement within 5 business days.
