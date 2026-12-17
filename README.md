# AI Usage Sentinel

Local, read-only monitoring of AI subscription usage.

**Status: pre-alpha development. No installable release yet.**

The initial provider is OpenAI, using the authenticated Codex App Server `account/rateLimits/read` method. A macOS proof of concept retrieved short- and long-window usage, reset timestamps, credit balances, reset credits and restriction flags. A 30-sample test at 60-second intervals completed without errors. Long-term reliability, authentication renewal and polling impact remain unverified.

## Goals

- Local collection and atomic JSON snapshots, with no additional cloud service.
- Provider-independent data model and CLI.
- Explicit distinction between missing, zero, stale and unavailable values.
- Read-only monitoring: no model requests, purchases or reset actions initiated by the collector.
- Optional Stream Deck integration, independent of the collector.

## Provider status

OpenAI: proof of concept only. Other providers: not implemented or tested. Stream Deck support is planned, not available.

## Development

See [architecture](docs/architecture.md), [proof of concept](docs/proof-of-concept.md) and [security policy](SECURITY.md) as the foundation is assembled. This project is independent and is not affiliated with OpenAI or Elgato.

## License

MIT.
