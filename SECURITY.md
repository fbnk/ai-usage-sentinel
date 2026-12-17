# Security policy

Pre-alpha: no supported release yet. Report suspected vulnerabilities privately to the repository owner via GitHub private vulnerability reporting if enabled; do not post credentials or account data in public issues.

The collector must delegate authentication to Codex, never read or export its credential store, and never persist raw RPC responses. Allowlist fields, validate types and redact diagnostics. Local state must be private by default. Do not expose a network listener by default. Never initiate purchases, model requests or quota resets. Treat provider text as untrusted data.

Use synthetic fixtures only. Do not commit account identifiers, tokens, personal usage snapshots or local configuration. Review staged changes before publishing.
