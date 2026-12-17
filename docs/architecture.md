# Architecture

Proposed pipeline: provider adapter -> normalized snapshot -> collector -> atomic local JSON -> CLI and optional integrations.

The initial OpenAI adapter will use Codex App Server over stdio with initialize, initialized and account/rateLimits/read. Start a fresh process per collection initially; compare persistent operation only if warranted. Use bounded timeouts, process cleanup and adaptive backoff. Manual refresh must respect backoff and minimum intervals.

Normalize provider, plan, usage windows (duration, used/remaining percentage, reset timestamp), limit groups, ordinary usage permission, credit balance as a lossless decimal string, unlimited/available flags, reset-credit count/type/status/grant/expiry, restriction flags and collector health. Individual limits and model identifiers are optional pending validation. Unknown, absent, zero and stale must remain distinct. Preserve last successful snapshot on failure; record last attempt separately. Compute countdowns locally. Avoid raw provider payloads and account IDs.

Use private state permissions and atomic replacement on the same filesystem. No additional cloud service, inbound listener or credentials managed by this project. Provider traffic still requires network access. CLI independent of Stream Deck. Other providers and integrations are planned only.

Deployment target: generic Linux systemd service, non-root, with Codex-managed authentication. macOS development supported as a goal. Python 3.11+ is the proposed baseline.
