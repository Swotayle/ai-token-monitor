# Security Policy

## Local-Only Design

AI Token Monitor is designed strictly for **local (`127.0.0.1`) use** on a developer's own machine.

- **Do not expose this service to the public internet** or untrusted networks without adding authentication, rate limiting, and TLS (HTTPS).
- The `/api/stats` and `/api/export` endpoints do **not** include authentication. Anyone who can reach the proxy port can read request metrics and export all recorded logs.

## Sensitive Files — Never Share or Commit

Never commit, publish, or share the following files:

- **`.env`** — May contain real API keys, tokens, or private target URLs.
- **`metrics.db` (and any `*.db` files)** — Stores real request timestamps, model names, token counts, and short previews (`prompt_preview`, first 100 characters) of user prompts.
- **`*.log`** — Runtime logs may contain request errors or local configuration details.

Make sure these patterns remain listed in `.gitignore` before pushing any changes to a repository.

## Reporting a Security Issue

If you discover a security vulnerability in AI Token Monitor, please avoid posting sensitive details or live credentials in public issues. Instead, open a minimal report describing the affected file and reproduction steps without real keys or private data.
