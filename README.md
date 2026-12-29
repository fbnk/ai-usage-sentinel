# AI Usage Sentinel

Local, read-only monitoring of AI subscription usage.

**Experimental release v0.1.0-alpha.1. Not production-ready.**

OpenAI is the initial provider, using authenticated Codex App Server `account/rateLimits/read`. The collector does not initiate model requests, purchases or resets. No additional cloud service or inbound listener is required.

## Quick start

Requirements: Linux or macOS, Python 3.11+, an authenticated Codex CLI (tested with 0.178.0), and network access to OpenAI. Install Codex from its [official repository](https://github.com/openai/codex) and authenticate as your own non-root user. For headless login, use `codex login --device-auth` if enabled for your account.

From a checkout of this repository:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-deps .
codex login status
ai-usage-sentinel refresh
ai-usage-sentinel status
ai-usage-sentinel --json status
```

Build isolation may download build tools; there are no additional Python runtime dependencies. Ensure Codex is on PATH. The default state file is `~/.local/state/ai-usage-sentinel/snapshot.json`.

Run continuously with `ai-usage-sentinel run` (Ctrl-C to stop), or follow the [Linux user-service guide](deploy/systemd/README.md). Do not run multiple collectors against the same state file. Manual refresh is deferred during the minimum interval or backoff, and unavailable while the daemon holds the lock. Status reads cached data without contacting OpenAI.

Optional configuration: copy `config.example.toml` to a private local file and pass `--config /path/to/config.toml` before the command. Use the same configuration and state path for all commands. Exit codes: 0 successful/fresh, 1 error or unavailable/stale data, 2 deferred, locked or invalid arguments.

## Validation and limitations

A 12-hour Linux observation completed 720/720 successful polls at 60-second intervals, with mean response time 1.302 s and peak service memory 62 MiB. This is a single-account observation, not a guarantee of zero quota impact or long-term reliability. Authentication renewal, other plans and real provider throttling remain unverified. Codex App Server is experimental and may change.

OpenAI is currently the only supported provider. Other providers are planned.

## Optional Stream Deck integration

The development branch includes an experimental Linux renderer for the 15-key Elgato Stream Deck Scissor Keys. It displays remaining five-hour and weekly usage, credits, reset credits and data freshness, with configurable pages, brightness and display power. It reads a minimal local JSON export without additional provider requests.

![Stream Deck running the OSS standard dashboard with synthetic demonstration data](integrations/streamdeck/assets/streamdeck-hardware-standard.webp)

*Actual hardware running the development version with synthetic demonstration data.*

- [Manual setup and configuration](integrations/streamdeck/README.md)
- [Experimental system-wide staging and removal](deploy/systemd/streamdeck/README.md)
- [Deployment acceptance procedure and results](deploy/systemd/streamdeck/acceptance.md)

These features are not included in the published v0.1.0-alpha.1 release. Automated deployment tests have passed. Independent Dell hardware acceptance at `e9205e4` reported functional PASS with explicit limitations. All three dashboard views were subsequently photographed on actual hardware running `9a1a476` in an isolated demonstration session; this is not a repeat of full system-service acceptance. See the [acceptance record](deploy/systemd/streamdeck/acceptance.md) for the remaining limitations. Production migration requires separate target-system acceptance and approval.

See [architecture](docs/architecture.md), [test results](docs/proof-of-concept.md) and [security policy](SECURITY.md). Keep credentials and real snapshots out of Git and backups that are not intended to contain them.

Independent project; not affiliated with OpenAI or Elgato.

## License

MIT.
