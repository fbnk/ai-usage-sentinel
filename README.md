# AI Usage Sentinel

Local, read-only monitoring of AI subscription usage.

**Status: pre-alpha development. No installable release yet.**

Initial provider: OpenAI via authenticated Codex App Server `account/rateLimits/read`. A macOS proof of concept retrieved usage windows, reset timestamps, credit balances, reset credits and restriction flags. A 30-sample test at 60-second intervals completed without errors. Long-term reliability, authentication renewal and polling impact remain unverified.

## Goals

- Local collection and atomic JSON snapshots without additional cloud services.
- Provider-independent data model and CLI.
- Distinguish missing, zero, stale and unavailable values.
- Read-only monitoring: no model requests, purchases or reset actions initiated by the collector.
- Optional Stream Deck integration, independent of the collector.

## Status

OpenAI: proof of concept only. Other providers and Stream Deck support are planned, not implemented.

See [architecture](docs/architecture.md), [proof of concept](docs/proof-of-concept.md) and [security policy](SECURITY.md). Independent project; not affiliated with OpenAI or Elgato.

## License

MIT.
