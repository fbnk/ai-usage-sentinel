# Changelog

## 0.1.0-alpha.2 (2026-12-29)

- Add optional Linux Stream Deck rendering, configurable pages, brightness and display power.
- Add local read-only display export with separate renderer permissions and no additional provider requests.
- Add experimental systemd staging and guarded staged-file removal; no automated activation or in-place upgrades.
- Add dashboard previews, hardware photographs and deployment documentation.
- Automated tests passed; independent Dell hardware acceptance at `e9205e4` reported functional PASS with limitations. Dashboard photographs at `9a1a476` are not full deployment acceptance.
- Target-host acceptance remains required; physical 300-second USB absence, Dell removal and post-removal ACL behavior remain unverified. See the deployment acceptance record.

This is an experimental prerelease, not production-ready.

## 0.1.0-alpha.1 (2026-12-18)

- Add OpenAI read-only Codex App Server provider and normalized usage, credits and reset-credit data.
- Add local CLI, private atomic snapshots, stale detection, bounded polling and adaptive backoff.
- Harden subprocess cleanup and state validation; preserve last successful data on provider failure.
- Add sanitized poll events and resource-limited Linux user service.
- Add 25 offline tests and Linux/macOS CI matrix.
- Validate installation, live polling, service restart and a 12-hour Linux run (720 successful polls, zero errors).
- Document installation, security limitations and experimental status.

Other providers and Stream Deck integration are not implemented.
