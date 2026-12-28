# Security policy

qwen-pilot runs a model-driven coding and research agent. For untrusted work, run it inside a container or VM.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting ("Report a vulnerability" on the repository's Security tab), or
contact the maintainer directly. Do not open a public issue, and do not include real secrets or personal data.

This is a small project maintained on a best-effort basis: no promised response time and no bug bounty.

## In scope

- The real API key or host reaching the agent's environment, logs or reports.
- Bypasses of the SSRF guard or the quote verifier.
- A poisoned web page or file making an agent run commands, read secrets or edit protected files.
- `qh install` damaging or weakening an existing OpenCode configuration.
