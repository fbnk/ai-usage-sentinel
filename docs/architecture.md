# Architecture

Provider adapter -> normalized snapshot -> collector -> atomic local JSON -> CLI and optional future integrations.

The OpenAI adapter uses Codex App Server over stdio with initialize, initialized and account/rateLimits/read. Each collection starts a fresh process with bounded RPC timeouts and cleanup. The collector uses adaptive backoff and a minimum polling interval; manual refresh respects both and is unavailable while the daemon holds the state lock.

The normalized snapshot includes provider, plan, usage windows, reset timestamps, limit groups, ordinary usage permission, credit balance as a decimal string, credit flags, reset-credit records and restriction flags. Missing and zero values are distinct. Last successful data is preserved on provider failure; status computes staleness and countdowns locally. Raw provider payloads and account IDs are not persisted by the collector.

State is validated before atomic replacement on the same filesystem, with private file permissions and a size limit. Sanitized poll events record status, timestamp, duration and error category. Codex manages its own authentication and may maintain its own logs and state outside this collector.

No additional cloud service or inbound listener is required. Provider traffic still requires network access. The CLI works independently of any future Stream Deck integration. Python 3.11+ is required; the Linux systemd user service is experimental. See the proof-of-concept report for observed results and limitations. Other providers and integrations remain planned only.
